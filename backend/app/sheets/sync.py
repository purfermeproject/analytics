"""Google Sheets synchronisation — PostgreSQL stays the source of truth.

Each sync rebuilds every managed tab from the database (clear + write), so it
is idempotent and can never duplicate rows. Tabs not managed by the app are
left untouched.
"""
from __future__ import annotations

import traceback
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import reports as R
from ..config import get_settings
from ..kpi import analytics as A
from ..kpi.data import Filters
from ..kpi.periods import today_ist
from ..models import SheetSyncRun
from ..settings_store import get_setting
from .client import SheetsClient, SheetsError, a1

TABS = [
    "Ad Spend & Wallet", "Recharges", "Events", "Event Charges", "Executive Summary", "Daily Performance", "Weekly Performance", "Monthly Performance", "Quarterly Performance",
    "Yearly Performance", "Platform Performance", "Product Performance", "Advertising Performance", "Campaign Performance",
    "Profitability", "Inventory", "Master Sales Data", "Master Advertising Data", "Product Master", "Import History",
]


def _cell(v):
    if v is None:
        return ""
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    return v


def ad_spend_table(db: Session) -> tuple[list[str], list[list]]:
    """Month × platform spend, results and wallet, from the first month with data to the latest."""
    from ..kpi.ad_wallet import ad_spend_dashboard
    probe = ad_spend_dashboard(db)
    start, end = probe["data_from"], probe["to"]
    if not start:
        return ["Month", "Platform"], []
    d = ad_spend_dashboard(db, start, end)
    cols = ["Month", "Platform", "Spend (₹)", "GST (₹)", "Spend incl. GST (₹)", "Recharged (₹)", "Wallet balance (₹)",
            "Impressions", "Clicks", "CTR (%)", "CPC (₹)", "Orders", "Revenue (₹)", "ROAS", "Cost per order (₹)"]
    rows = []
    rnd = lambda v, n=2: None if v is None else round(float(v), n)  # noqa: E731
    for p in d["platforms"]:
        for r in p["rows"]:
            if not (r["has_data"] or r["recharged"]):
                continue
            rows.append([r["month"].strftime("%b %Y"), p["label"], rnd(r["spend"]), rnd(r["gst"]), rnd(r["spend_incl_gst"]),
                         rnd(r["recharged"]), rnd(r["wallet_balance"]), rnd(r["impressions"], 0), rnd(r["clicks"], 0),
                         None if r["ctr"] is None else round(r["ctr"] * 100, 2), rnd(r["cpc"]), rnd(r["orders"], 0),
                         rnd(r["revenue"]), rnd(r["roas"]), rnd(r["cost_per_order"])])
    rows.sort(key=lambda x: (datetime.strptime(x[0], "%b %Y"), x[1]))
    return cols, rows


def recharges_table(db: Session) -> tuple[list[str], list[list]]:
    from sqlalchemy import select

    from ..models import Recharge
    from ..platforms import AD_PLATFORMS
    cols = ["Date", "Platform", "Amount (₹)", "Payment mode", "Reference", "Notes", "Entered by"]
    q = select(Recharge).order_by(Recharge.recharge_date, Recharge.id)
    return cols, [[r.recharge_date, AD_PLATFORMS.get(r.ad_platform, r.ad_platform), float(r.amount), r.payment_mode,
                   r.reference, r.notes, r.created_by] for r in db.scalars(q)]


def events_table(db: Session) -> tuple[list[str], list[list]]:
    from ..api.events import events_summary
    cols = ["Start date", "End date", "Event", "Type", "City", "Venue", "Status", "Charges (₹, incl. GST)", "GST in charges (₹)",
            "Sales at event (₹)", "Orders", "Net (₹)", "Paid personally (₹)", "Notes"]
    items = sorted(events_summary(db)["items"], key=lambda i: (i["start_date"], i["id"]))
    return cols, [[i["start_date"], i["end_date"], i["name"], i["event_type"], i["city"], i["venue"], i["status"], i["cost"], i["gst"],
                   i["sales_amount"], i["orders"], i["net"], i["paid_personally"], i["notes"]] for i in items]


def event_charges_table(db: Session) -> tuple[list[str], list[list]]:
    from sqlalchemy import select

    from ..models import Event, EventExpense
    cols = ["Event date", "Event", "Charge date", "Category", "Description", "Amount (₹, incl. GST)", "GST (₹)", "Payment mode",
            "Paid by", "Reference", "Notes"]
    q = (select(Event, EventExpense).join(EventExpense, EventExpense.event_id == Event.id)
         .order_by(Event.start_date, Event.id, EventExpense.expense_date, EventExpense.id))
    return cols, [[e.start_date, e.name, x.expense_date, x.category, x.description, float(x.amount),
                   None if x.gst_amount is None else float(x.gst_amount), x.payment_mode, x.paid_by, x.reference, x.notes]
                  for e, x in db.execute(q)]


def build_tabs(db: Session) -> dict[str, list[list]]:
    ctx = A.Ctx.load(db)
    w = R.default_windows(db, today_ist(), ctx.fy_month)
    fy = Filters(*w["fytd"])
    limit = get_settings().sheets_max_master_rows
    tables: dict[str, R.Table] = {
        "Ad Spend & Wallet": ad_spend_table(db),
        "Recharges": recharges_table(db),
        "Events": events_table(db),
        "Event Charges": event_charges_table(db),
        "Executive Summary": R.executive_summary(ctx, w["as_of"][1]),
        "Daily Performance": R.period_performance(ctx, "day", *w["day"]),
        "Weekly Performance": R.period_performance(ctx, "week", *w["week"]),
        "Monthly Performance": R.period_performance(ctx, "month", *w["month"]),
        "Quarterly Performance": R.period_performance(ctx, "quarter", *w["quarter"]),
        "Yearly Performance": R.period_performance(ctx, "year", *w["year"]),
        "Platform Performance": R.platform_performance(ctx, fy),
        "Product Performance": R.product_performance(ctx, fy),
        "Advertising Performance": R.advertising_performance(ctx, fy),
        "Campaign Performance": R.campaign_performance(ctx, fy),
        "Profitability": R.profitability_table(ctx, fy),
        "Inventory": R.inventory_table(ctx, Filters(*w["as_of"])),
        "Master Sales Data": R.master_sales(db, limit),
        "Master Advertising Data": R.master_ads(db, limit),
        "Product Master": R.product_master(db),
        "Import History": R.import_history(db),
    }
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    out = {}
    for title, (cols, rows) in tables.items():
        note = [f"Generated by Pur' Ferme Analytics at {stamp} UTC — do not edit (overwritten on every sync)."]
        out[title] = [note, cols] + [[_cell(v) for v in r] for r in rows]
    return out


def run_sync(db: Session, trigger: str = "manual", client: SheetsClient | None = None) -> SheetSyncRun:
    sid = (get_setting(db, "sheets") or {}).get("spreadsheet_id") or get_settings().google_sheets_spreadsheet_id
    run = SheetSyncRun(spreadsheet_id=sid, trigger=trigger, status="running", attempts=1)
    db.add(run)
    db.commit()
    if not sid:
        run.status, run.error, run.finished_at = "skipped", "No spreadsheet configured (Settings → Google Sheets).", datetime.now(timezone.utc)
        db.commit()
        return run
    try:
        client = client or SheetsClient.from_settings()
        tabs = build_tabs(db)
        existing = set(client.sheet_titles(sid))
        client.add_sheets(sid, [t for t in TABS if t not in existing])
        client.batch_clear(sid, [a1(t) for t in TABS])
        client.batch_write(sid, [(f"{a1(t)}!A1", tabs[t]) for t in TABS])
        run.status = "success"
        run.tabs = {t: len(tabs[t]) - 2 for t in TABS}
    except (SheetsError, Exception) as exc:  # record every failure for the retry UI
        run.status = "failed"
        run.error = f"{type(exc).__name__}: {exc}"[:4000]
        if not isinstance(exc, SheetsError):
            run.error += "\n" + traceback.format_exc(limit=3)[-1500:]
    run.finished_at = datetime.now(timezone.utc)
    db.commit()
    return run


def sync_status(db: Session) -> dict:
    last = db.scalar(select(SheetSyncRun).order_by(SheetSyncRun.id.desc()).limit(1))
    last_ok = db.scalar(select(SheetSyncRun).where(SheetSyncRun.status == "success").order_by(SheetSyncRun.id.desc()).limit(1))
    s = get_settings()
    return {
        "configured": bool(s.google_service_account_json or s.google_service_account_file),
        "spreadsheet_id": (get_setting(db, "sheets") or {}).get("spreadsheet_id") or s.google_sheets_spreadsheet_id,
        "auto_sync": (get_setting(db, "sheets") or {}).get("auto_sync", True) and s.sheets_auto_sync,
        "last_run": _run(last), "last_success": _run(last_ok), "tabs": TABS,
    }


def _run(r: SheetSyncRun | None):
    if r is None:
        return None
    return {"id": r.id, "status": r.status, "trigger": r.trigger, "started_at": r.started_at, "finished_at": r.finished_at,
            "error": r.error, "tabs": r.tabs}
