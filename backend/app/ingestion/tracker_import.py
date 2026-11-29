"""Import an Ad Spend Tracker workbook (Excel) into the database.

- Recharge Log  -> recharges (a row already present with the same date, platform, amount and reference is skipped)
- Settings      -> ad wallet settings (GST % and opening balance per platform)
- Ad Data       -> ad_performance, ONLY for platform + month combinations that have no advertising data yet.
                   Months already filled from original platform reports are left untouched (never double counted).

The ad rows are recorded as one committed import (visible in Import History, can be rolled back).
"""
from __future__ import annotations

import hashlib
import io
import uuid
from collections import defaultdict
from datetime import date, datetime, timezone

from openpyxl import load_workbook
from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from ..models import AdPerformance, ImportRecord, Recharge, RecordChange, UploadBatch
from ..platforms import SOURCE_PLATFORMS as SOURCES
from ..settings_store import get_setting, set_setting

LABEL_TO_KEY = {"amazon ads": "amazon_ads", "flipkart ads": "flipkart_ads", "instamart ads": "instamart_ads",
                "swiggy instamart ads": "instamart_ads", "meta ads": "meta_ads", "google ads": "google_ads"}
AD_SOURCE = {"amazon_ads": "amazon_ads", "flipkart_ads": "flipkart_ads", "instamart_ads": "instamart",
             "meta_ads": "meta_ads", "google_ads": "google_ads"}


class TrackerError(ValueError):
    pass


def _d(v) -> date | None:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, str):
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y"):
            try:
                return datetime.strptime(v.strip(), fmt).date()
            except ValueError:
                pass
    return None


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).replace(",", "").replace("₹", "").strip())
    except ValueError:
        return None


def _key(label) -> str | None:
    return LABEL_TO_KEY.get(str(label or "").strip().lower())


def _txt(v, n):
    return None if v in (None, "") else str(v).strip()[:n]


def read_workbook(data: bytes) -> dict:
    try:
        wb = load_workbook(io.BytesIO(data), data_only=True)
    except Exception as exc:  # noqa: BLE001
        raise TrackerError(f"Not a readable Excel file: {exc}") from exc
    if not ({"Recharge Log", "Ad Data", "Settings"} & set(wb.sheetnames)):
        raise TrackerError("This doesn't look like the Ad Spend Tracker (no 'Recharge Log', 'Ad Data' or 'Settings' sheet).")
    out: dict = {"recharges": [], "wallets": {}, "ads": [], "skipped": []}
    if "Settings" in wb.sheetnames:
        st = wb["Settings"]
        for r in range(1, 40):
            k = _key(st.cell(row=r, column=1).value)
            if not k:
                continue
            gst, opening = _num(st.cell(row=r, column=2).value), _num(st.cell(row=r, column=3).value)
            if gst is not None and gst <= 1:
                gst *= 100  # tracker stores 18% as 0.18
            out["wallets"][k] = {"gst_rate": 18.0 if gst is None else round(gst, 4), "opening_balance": opening or 0.0}
    if "Recharge Log" in wb.sheetnames:
        for i, row in enumerate(wb["Recharge Log"].iter_rows(min_row=2, max_col=6, values_only=True), start=2):
            if not any(v not in (None, "") for v in row[:3]):
                continue
            d, k, amt = _d(row[0]), _key(row[1]), _num(row[2])
            if not (d and k and amt):
                out["skipped"].append(f"Recharge Log row {i}: needs a date, a platform from the list and an amount")
                continue
            out["recharges"].append({"recharge_date": d, "ad_platform": k, "amount": round(amt, 2),
                                     "payment_mode": _txt(row[3], 40), "reference": _txt(row[4], 200), "notes": _txt(row[5], 2000)})
    if "Ad Data" in wb.sheetnames:
        for i, row in enumerate(wb["Ad Data"].iter_rows(min_row=2, max_col=11, values_only=True), start=2):
            if not row[0] and row[4] in (None, ""):
                continue
            k, start, end, spend = _key(row[0]), _d(row[1]), _d(row[2]), _num(row[4])
            if not (k and start and spend is not None):
                out["skipped"].append(f"Ad Data row {i}: needs a platform, a period start and spend")
                continue
            end = end or start
            out["ads"].append({"ad_platform": k, "period_start": start, "period_end": end,
                               "campaign_name": _txt(row[3], 500) or "(all campaigns)", "spend": spend,
                               "impressions": _num(row[5]), "clicks": _num(row[6]), "attributed_orders": _num(row[7]),
                               "attributed_revenue": _num(row[8]), "attribution_window": _txt(row[9], 200),
                               "source": _txt(row[10], 300)})
    return out


def import_tracker(db: Session, data: bytes, file_name: str, user_email: str | None) -> dict:
    wb = read_workbook(data)
    result = {"recharges_added": 0, "recharges_already_there": 0, "wallets_updated": [], "ad_rows_added": 0,
              "months_added": [], "months_already_in_app": [], "skipped_rows": wb["skipped"][:50], "import_id": None}

    # recharges
    for r in wb["recharges"]:
        q = select(Recharge.id).where(Recharge.recharge_date == r["recharge_date"], Recharge.ad_platform == r["ad_platform"],
                                      Recharge.amount == r["amount"])
        q = q.where(Recharge.reference.is_(None) if r["reference"] is None else Recharge.reference == r["reference"])
        if db.scalar(q.limit(1)) is not None:
            result["recharges_already_there"] += 1
            continue
        db.add(Recharge(**r, created_by=user_email))
        result["recharges_added"] += 1

    # wallet settings
    if wb["wallets"]:
        cur = get_setting(db, "ad_wallets") or {}
        changed = False
        for k, w in wb["wallets"].items():
            if cur.get(k) != w:
                cur[k] = w
                changed = True
                result["wallets_updated"].append(k)
        if changed:
            set_setting(db, "ad_wallets", cur, user_email)

    # ad data: only platform-months with no data yet
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for a in wb["ads"]:
        groups[(a["ad_platform"], a["period_start"], a["period_end"])].append(a)
    new_rows: list[dict] = []
    for (k, start, end), rows in sorted(groups.items()):
        label = f"{k} {start:%b %Y}" if start.day == 1 and (end.month, end.year) == (start.month, start.year) else f"{k} {start}–{end}"
        overlap = db.scalar(select(AdPerformance.id).where(and_(AdPerformance.ad_platform == k, AdPerformance.period_start <= end,
                                                                 AdPerformance.period_end >= start)).limit(1))
        if overlap is not None:
            result["months_already_in_app"].append(label)
            continue
        result["months_added"].append(label)
        new_rows.extend(rows)

    if new_rows:
        checksum = hashlib.sha256(data).hexdigest()
        batch = UploadBatch(id=uuid.uuid4(), original_filename=file_name, file_size=len(data), checksum=checksum,
                            uploaded_by=user_email, status="processed", details={"kind": "ad_spend_tracker"})
        db.add(batch)
        db.flush()
        starts = [r["period_start"] for r in new_rows]
        ends = [r["period_end"] for r in new_rows]
        imp = ImportRecord(id=uuid.uuid4(), batch_id=batch.id, file_name=file_name, archive_path=file_name, sheet_name="Ad Data",
                           checksum=checksum, file_size=len(data), source_platform="ad_spend_tracker", report_type="ad_spend_tracker",
                           dataset="ads", granularity="campaign", uploaded_by=user_email, report_start=min(starts),
                           report_end=max(ends), total_records=len(new_rows), inserted_records=len(new_rows), status="committed",
                           committed_at=datetime.now(timezone.utc),
                           preview={"note": "Ad data typed or kept in the Ad Spend Tracker (months with no imported report)",
                                    "months": result["months_added"]})
        db.add(imp)
        db.flush()
        seen = set()
        for r in new_rows:
            k = r["ad_platform"]
            raw = f"tracker|{k}|{r['period_start']}|{r['period_end']}|{r['campaign_name']}"
            n = 2
            while raw in seen:
                raw = f"tracker|{k}|{r['period_start']}|{r['period_end']}|{r['campaign_name']}|{n}"
                n += 1
            seen.add(raw)
            rk = hashlib.sha256(raw.encode()).hexdigest()
            src = SOURCES.get(AD_SOURCE.get(k, k), {})
            db.add(AdPerformance(
                record_key=rk, granularity="campaign", date=r["period_start"], period_start=r["period_start"],
                period_end=r["period_end"], is_daily=r["period_start"] == r["period_end"], ad_platform=k,
                source_platform=AD_SOURCE.get(k, k), sales_channel=src.get("sales_channel"), campaign_name=r["campaign_name"],
                spend=r["spend"], impressions=r["impressions"], clicks=r["clicks"], attributed_orders=r["attributed_orders"],
                attributed_revenue=r["attributed_revenue"], attribution_window=r["attribution_window"],
                source_report=f"Ad Spend Tracker ({r['source'] or 'typed'})"[:400], import_id=imp.id, last_import_id=imp.id))
            db.add(RecordChange(import_id=imp.id, table_name=AdPerformance.__tablename__, record_key=rk, action="insert"))
        result["ad_rows_added"] = len(new_rows)
        result["import_id"] = str(imp.id)
    db.commit()
    return result
