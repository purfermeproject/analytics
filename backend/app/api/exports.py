"""Report exports: Excel, CSV, PDF summary; consolidated monthly report."""
from __future__ import annotations

import io
from datetime import date

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from .. import reports as R
from ..auth import CurrentUser, require
from ..db import get_db
from ..exports.builders import PdfUnavailable, to_csv, to_xlsx
from ..exports.builders import to_pdf as _to_pdf
from ..kpi import analytics as A
from ..kpi import periods
from ..kpi.data import Filters
from .deps import filters_dep

router = APIRouter(prefix="/api/exports", tags=["exports"])

REPORTS = {
    "platform": ("Platform performance", lambda ctx, f, db: R.platform_performance(ctx, f)),
    "monthly": ("Monthly business performance", lambda ctx, f, db: R.period_performance(ctx, "month", f.start, f.end)),
    "daily": ("Daily performance", lambda ctx, f, db: R.period_performance(ctx, "day", f.start, f.end)),
    "weekly": ("Weekly performance", lambda ctx, f, db: R.period_performance(ctx, "week", f.start, f.end)),
    "product": ("Product performance", lambda ctx, f, db: R.product_performance(ctx, f)),
    "campaign": ("Campaign performance", lambda ctx, f, db: R.campaign_performance(ctx, f)),
    "advertising": ("Advertising performance", lambda ctx, f, db: R.advertising_performance(ctx, f)),
    "profitability": ("Profitability", lambda ctx, f, db: R.profitability_table(ctx, f)),
    "inventory": ("Inventory", lambda ctx, f, db: R.inventory_table(ctx, f)),
    "import_history": ("Import history", lambda ctx, f, db: R.import_history(db)),
    "master_advertising": ("Standardised advertising data (all platforms)", lambda ctx, f, db: R.master_ads(db, 500_000, f.start, f.end)),
    "master_sales": ("Standardised sales data (all platforms)", lambda ctx, f, db: R.master_sales(db, 500_000, f.start, f.end)),
}


def to_pdf(*a, **k) -> bytes:
    try:
        return _to_pdf(*a, **k)
    except PdfUnavailable as e:
        raise HTTPException(501, str(e)) from e


def _send(data: bytes, filename: str, media: str) -> StreamingResponse:
    return StreamingResponse(io.BytesIO(data), media_type=media, headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/monthly-consolidated")
def monthly_consolidated(month: str = Query(..., description="YYYY-MM"), format: str = "xlsx", db: Session = Depends(get_db),
                         _: CurrentUser = Depends(require("export"))):
    try:
        y, m = (int(x) for x in month.split("-"))
        start = date(y, m, 1)
    except ValueError as exc:
        raise HTTPException(400, "month must be YYYY-MM") from exc
    f = Filters(start, periods.month_end(start))
    ctx = A.Ctx.load(db)
    sheets = {
        "Executive Summary": R.executive_summary(ctx, f.end),
        "Daily Performance": R.period_performance(ctx, "day", f.start, f.end),
        "Platform Performance": R.platform_performance(ctx, f),
        "Product Performance": R.product_performance(ctx, f),
        "Advertising": R.advertising_performance(ctx, f),
        "Campaigns": R.campaign_performance(ctx, f),
        "Profitability": R.profitability_table(ctx, f),
        "Inventory": R.inventory_table(ctx, f),
    }
    name = f"PurFerme_Monthly_Report_{start:%Y-%m}"
    if format == "pdf":
        sec = [(k, *sheets[k]) for k in ("Executive Summary", "Platform Performance", "Profitability", "Product Performance", "Campaigns")]
        pdf = to_pdf("Pur' Ferme — Monthly Business Report", f"{start:%B %Y} · All platforms · Amounts in INR", sec,
                     A.overview(ctx, f)["notes"])
        return _send(pdf, f"{name}.pdf", "application/pdf")
    return _send(to_xlsx(sheets, f"Pur' Ferme Monthly Report {start:%b %Y}"), f"{name}.xlsx",
                 "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def _tracker_rows(db: Session) -> list[list]:
    from sqlalchemy import func, select

    from ..exports.tracker import AD_PLATFORM_LABEL, IMPORTED_PREFIX
    from ..kpi.data import load_ads
    from ..models import AdPerformance

    lo, hi = db.execute(select(func.min(AdPerformance.period_start), func.max(AdPerformance.period_end))).one()
    if lo is None:
        return []
    ads = load_ads(db, Filters(lo, hi))  # one reporting level per platform/period: never double counted
    rows = []
    src = {}
    if not ads.empty:
        ids = [int(i) for i in ads["id"]]
        for i in range(0, len(ids), 500):
            for rid, rep in db.execute(select(AdPerformance.id, AdPerformance.source_report).where(AdPerformance.id.in_(ids[i:i + 500]))):
                src[rid] = rep
    for r in ads.itertuples():
        label = AD_PLATFORM_LABEL.get(r.ad_platform, r.ad_platform)
        val = lambda v: None if v is None or (isinstance(v, float) and v != v) else float(v)
        rows.append([label, r.period_start, r.period_end, r.campaign_name or r.campaign_id or "(all campaigns)", val(r.spend), val(r.impressions),
                     val(r.clicks), val(r.attributed_orders), val(r.attributed_revenue), r.attribution_window,
                     IMPORTED_PREFIX + (src.get(int(r.id)) or r.source_platform)])
    return rows


def _tracker_response(db: Session, existing_bytes: bytes | None):
    from sqlalchemy import select

    from ..exports.tracker import build_tracker, read_tracker

    existing = None
    if existing_bytes:
        try:
            existing = read_tracker(existing_bytes)
        except Exception as exc:
            raise HTTPException(400, f"Could not read the tracker file you attached: {exc}") from exc
    from ..exports.tracker import AD_PLATFORM_LABEL
    from ..models import Recharge
    from ..settings_store import get_setting

    existing = existing or {"recharges": [], "manual_rows": [], "gst": {}, "opening": {}}
    seen = {(r[0], r[1], round(float(r[2] or 0), 2)) for r in existing["recharges"] if r[0]}
    for r in db.scalars(select(Recharge).order_by(Recharge.recharge_date)):
        label = AD_PLATFORM_LABEL.get(r.ad_platform, r.ad_platform)
        if (r.recharge_date, label, round(float(r.amount), 2)) not in seen:
            existing["recharges"].append([r.recharge_date, label, float(r.amount), r.payment_mode, r.reference, r.notes])
    existing["recharges"].sort(key=lambda x: (x[0] or date.min) if isinstance(x[0], date) else date.min)
    for key, w in (get_setting(db, "ad_wallets") or {}).items():
        label = AD_PLATFORM_LABEL.get(key, key)
        existing["gst"].setdefault(label, float(w.get("gst_rate", 18.0)) / 100)
        existing["opening"].setdefault(label, float(w.get("opening_balance") or 0.0))
    data, stats = build_tracker(_tracker_rows(db), existing)
    resp = _send(data, "PurFerme_Ad_Spend_Tracker.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp.headers["X-Tracker-Stats"] = ";".join(f"{k}={v if not isinstance(v, list) else '|'.join(v)}" for k, v in stats.items())
    resp.headers["Access-Control-Expose-Headers"] = "Content-Disposition, X-Tracker-Stats"
    return resp


@router.get("/ad-spend-tracker")
def ad_spend_tracker(db: Session = Depends(get_db), _: CurrentUser = Depends(require("export"))):
    """New ad spend & recharge tracker filled from all imported advertising reports."""
    return _tracker_response(db, None)


@router.post("/ad-spend-tracker")
async def update_ad_spend_tracker(tracker: UploadFile = File(...), db: Session = Depends(get_db), _: CurrentUser = Depends(require("export"))):
    """Refresh an existing tracker: Ad Data is rebuilt from imported reports; the Recharge Log, Settings and
    manually typed Ad Data rows from the attached file are kept."""
    data = await tracker.read(30 * 1024 * 1024)
    return _tracker_response(db, data)


@router.get("/all-data")
def all_data(db: Session = Depends(get_db), _: CurrentUser = Depends(require("export"))):
    """Everything in one Excel file: recharges, wallet settings, ad/sales/settlement/inventory data, imports."""
    from ..exports.backup import build_backup
    stamp = date.today().isoformat()
    return _send(build_backup(db), f"PurFerme_All_Data_{stamp}.xlsx",
                 "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.get("/{report}")
def export(report: str, format: str = "xlsx", f: Filters = Depends(filters_dep), db: Session = Depends(get_db),
           _: CurrentUser = Depends(require("export"))):
    if report not in REPORTS:
        raise HTTPException(404, f"Unknown report. Available: {', '.join(REPORTS)}")
    title, fn = REPORTS[report]
    ctx = A.Ctx.load(db)
    cols, rows = fn(ctx, f, db)
    name = f"PurFerme_{report}_{f.start.isoformat()}_{f.end.isoformat()}"
    if format == "csv":
        return _send(to_csv(cols, rows), f"{name}.csv", "text/csv")
    if format == "pdf":
        return _send(to_pdf(f"Pur' Ferme — {title}", f"{f.start:%d %b %Y} – {f.end:%d %b %Y} · Amounts in INR", [(title, cols, rows)]),
                     f"{name}.pdf", "application/pdf")
    if format == "xlsx":
        return _send(to_xlsx({title: (cols, rows)}), f"{name}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    raise HTTPException(400, "format must be xlsx, csv or pdf")
