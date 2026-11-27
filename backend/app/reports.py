"""Tabular report builders shared by exports (Excel/CSV/PDF) and Google Sheets sync.

Each builder returns ``(columns, rows)`` with plain Python values.
"""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .kpi import analytics as A
from .kpi import periods
from .kpi.data import Filters
from .models import AdPerformance, ImportRecord, Product, SalesPerformance

Table = tuple[list[str], list[list]]


def _r(v, nd=2):
    if v is None:
        return None
    if isinstance(v, float):
        return round(v, nd)
    return v


def latest_data_date(db: Session) -> date | None:
    a = db.scalar(select(func.max(SalesPerformance.period_end)))
    b = db.scalar(select(func.max(AdPerformance.period_end)))
    vals = [d for d in (a, b) if d]
    return max(vals) if vals else None


def earliest_data_date(db: Session) -> date | None:
    a = db.scalar(select(func.min(SalesPerformance.period_start)))
    b = db.scalar(select(func.min(AdPerformance.period_start)))
    vals = [d for d in (a, b) if d]
    return min(vals) if vals else None


KPI_ROWS = [("revenue", "Revenue"), ("net_revenue", "Net revenue"), ("orders", "Orders"), ("units_sold", "Units sold"),
            ("aov", "Average order value"), ("spend", "Ad spend"), ("attributed_revenue", "Ad-attributed revenue"),
            ("roas", "ROAS (platform attributed)"), ("mer", "MER"), ("tacos", "TACOS %"), ("ctr", "CTR %"), ("cpc", "CPC"),
            ("cvr", "CVR %"), ("gross_profit", "Gross profit"), ("contribution_margin", "Contribution margin")]


def executive_summary(ctx: A.Ctx, as_of: date) -> Table:
    mtd = Filters(date(as_of.year, as_of.month, 1), as_of)
    lm_s = periods.add_months(mtd.start, -1)
    lm = Filters(lm_s, periods.month_end(lm_s))
    fy = Filters(periods.fiscal_year_start(as_of, ctx.fy_month), as_of)
    ov_mtd = A.overview(ctx, mtd)["kpis"]
    ov_lm = A.overview(ctx, lm)["kpis"]
    ov_fy = A.overview(ctx, fy)["kpis"]
    cols = ["Metric", f"MTD (to {as_of.isoformat()})", "Previous MTD", "Change %", f"Last month ({lm_s:%b %Y})", "FY to date"]
    rows = []
    for k, label in KPI_ROWS:
        m = ov_mtd.get(k, {})
        rows.append([label, _r(m.get("value")), _r(m.get("previous")), _r(m.get("change_pct"), 1),
                     _r(ov_lm.get(k, {}).get("value")), _r(ov_fy.get(k, {}).get("value"))])
    return cols, rows


def period_performance(ctx: A.Ctx, grain: str, start: date, end: date, fiscal: bool = True) -> Table:
    ts = A.timeseries(ctx, Filters(start, end), grain, fiscal)
    cols = ["Period", "Period start", "Revenue", "Orders", "Units sold", "AOV", "Ad spend", "Attributed revenue", "ROAS", "MER",
            "TACOS %", "Impressions", "Clicks", "CTR %", "CPC", "CVR %"]
    rows = []
    for r in ts["series"]:
        rows.append([r["label"], r["bucket"].isoformat(), _r(r["revenue"]), _r(r["orders"]), _r(r["units_sold"]),
                     _r(A.safe_div(r["revenue"], r["orders"])), _r(r["spend"]), _r(r["attributed_revenue"]), _r(r["roas"]),
                     _r(r["mer"]), _r(r["tacos"]), _r(r["impressions"]), _r(r["clicks"]), _r(r["ctr"]), _r(r["cpc"]), _r(r["cvr"])])
    return cols, rows


def platform_performance(ctx: A.Ctx, f: Filters) -> Table:
    pv = A.platforms_view(ctx, f)
    cols = ["Platform", "Type", "Revenue", "Orders", "Ad spend", "Attributed revenue", "ROAS", "MER", "TACOS %", "CTR %", "CPC",
            "CVR %", "Contribution margin", "Available inventory", "Revenue growth %"]
    rows = [[r["label"], r["type"], _r(r["revenue"]), _r(r["orders"]), _r(r["spend"]), _r(r["attributed_revenue"]), _r(r["roas"]),
             _r(r["mer"]), _r(r["tacos"]), _r(r["ctr"]), _r(r["cpc"]), _r(r["cvr"]), _r(r["contribution_margin"]),
             _r(r["available_inventory"]), _r(r["growth_pct"], 1)] for r in pv["rows"]]
    return cols, rows


def product_performance(ctx: A.Ctx, f: Filters) -> Table:
    pr = A.products(ctx, f)["products"]
    cols = ["Product", "Internal SKU", "Category", "Revenue", "Units sold", "Orders", "Return rate %", "Ad spend (direct)", "ROAS",
            "COGS", "Gross profit", "Available inventory", "Days of cover", "Growth %", "Mapped"]
    rows = [[p["name"], p.get("internal_sku"), p.get("category"), _r(p.get("revenue")), _r(p.get("units_sold")), _r(p.get("orders")),
             _r(p.get("return_rate")), _r(p.get("ad_spend")), _r(p.get("roas")), _r(p.get("cogs")), _r(p.get("gross_profit")),
             _r(p.get("available_inventory")), _r(p.get("days_of_cover"), 1), _r(p.get("growth_pct"), 1),
             "yes" if p.get("mapped") else "no"] for p in pr]
    return cols, rows


def advertising_performance(ctx: A.Ctx, f: Filters) -> Table:
    cols = ["Month", "Ad platform", "Spend", "Impressions", "Clicks", "CTR %", "CPC", "CPM", "Attributed orders", "CVR %", "CPO",
            "Attributed revenue", "ROAS", "ACOS %", "Attribution windows"]
    rows = []
    for b in A.bucket_list(f.start, f.end, "month", ctx.fy_month, True):
        mf = f.shifted(max(b, f.start), min(periods.month_end(b), f.end))
        for r in A.ad_platform_breakdown(ctx, mf):
            rows.append([b.strftime("%b %Y"), r["label"], _r(r["spend"]), _r(r["impressions"]), _r(r["clicks"]), _r(r["ctr"]),
                         _r(r["cpc"]), _r(r["cpm"]), _r(r["attributed_orders"]), _r(r["cvr"]), _r(r["cpo"]),
                         _r(r["attributed_revenue"]), _r(r["roas"]), _r(r["acos"]), ", ".join(r["attribution_windows"])])
    return cols, rows


def campaign_performance(ctx: A.Ctx, f: Filters, level: str = "campaign") -> Table:
    c = A.campaigns(ctx, f, level)
    extra = [k for k in A.LEVEL_KEYS[level] if k != "campaign_name"]
    cols = ["Ad platform", "Campaign", *[k.replace("_", " ").title() for k in extra], "Destination channel", "Status", "Spend",
            "Impressions", "Clicks", "CTR %", "CPC", "Orders", "CVR %", "CPO", "Attributed revenue", "ROAS", "ACOS %",
            "ROAS change %", "Indicators"]
    rows = [[r["ad_platform_label"], r["campaign_name"], *[r.get(k) for k in extra], r["channel_label"], r.get("campaign_status"),
             _r(r["spend"]), _r(r["impressions"]), _r(r["clicks"]), _r(r["ctr"]), _r(r["cpc"]), _r(r["attributed_orders"]),
             _r(r["cvr"]), _r(r["cpo"]), _r(r["attributed_revenue"]), _r(r["roas"]), _r(r["acos"]), _r(r["roas_change_pct"], 1),
             "; ".join(i["label"] for i in r["indicators"])] for r in c["rows"]]
    return cols, rows


def profitability_table(ctx: A.Ctx, f: Filters, by: str = "channel") -> Table:
    p = A.profitability(ctx, f, by)
    cols = ["Channel" if by == "channel" else "Product", "Revenue", "Revenue ex-GST", "Net realised revenue", "COGS", "Gross profit",
            "Gross margin %", "Commission", "Fulfilment", "Shipping", "Packaging", "Other deductions", "Ad spend",
            "Contribution margin", "Contribution margin %", "Break-even ROAS", "Status", "Notes"]
    rows = [[r["label"], _r(r["revenue"]), _r(r["revenue_ex_gst"]), _r(r["net_realised_revenue"]), _r(r["cogs"]), _r(r["gross_profit"]),
             _r(r["gross_margin_pct"]), _r(r["marketplace_commission"]), _r(r["fulfilment_charges"]), _r(r["shipping_charges"]),
             _r(r["packaging_cost"]), _r(r["other_deductions"]), _r(r["ad_spend"]), _r(r["contribution_margin"]),
             _r(r["contribution_margin_pct"]), _r(r["break_even_roas"]), "Provisional" if r["provisional"] else "Final",
             "; ".join(r["provisional_reasons"])] for r in p["rows"]]
    t = p.get("totals")
    if t:
        rows.append(["TOTAL", _r(t["revenue"]), _r(t["revenue_ex_gst"]), _r(t["net_realised_revenue"]), _r(t["cogs"]), _r(t["gross_profit"]),
                     _r(t["gross_margin_pct"]), _r(t["marketplace_commission"]), _r(t["fulfilment_charges"]), _r(t["shipping_charges"]),
                     _r(t["packaging_cost"]), _r(t["other_deductions"]), _r(t["ad_spend"]), _r(t["contribution_margin"]),
                     _r(t["contribution_margin_pct"]), _r(t["break_even_roas"]), "Provisional" if t["provisional"] else "Final", ""])
    return cols, rows


def inventory_table(ctx: A.Ctx, f: Filters) -> Table:
    inv = A.inventory(ctx, f)
    cols = ["Platform", "Product", "Snapshot date", "Available", "Reserved", "In transit", "Locations", "Avg daily sales",
            "Days of cover", "Out-of-stock days", "Sell-through %", "Reorder qty", "Status"]
    rows = [[r["platform_label"], r["name"], r["snapshot_date"].isoformat() if hasattr(r["snapshot_date"], "isoformat") else r["snapshot_date"],
             _r(r["available_qty"]), _r(r["reserved_qty"]), _r(r["in_transit_qty"]), r["locations"], _r(r["avg_daily_sales"]),
             _r(r["days_of_cover"], 1), r["out_of_stock_days"], _r(r["sell_through_pct"], 1), _r(r["reorder_qty"], 0), r["status"]]
            for r in inv.get("rows", [])]
    return cols, rows


def master_sales(db: Session, limit: int, start: date | None = None, end: date | None = None) -> Table:
    cols = ["Date", "Period start", "Period end", "Platform", "Source", "Granularity", "Order ID", "SKU", "Product ref", "Product ID",
            "Gross sales", "Discounts", "Refunds", "Net sales", "Taxes", "Orders", "Units", "Returned", "Cancelled", "City", "State",
            "Source report"]
    q = select(SalesPerformance).order_by(SalesPerformance.period_start.desc(), SalesPerformance.id.desc()).limit(limit)
    if start and end:
        q = q.where(SalesPerformance.period_start >= start, SalesPerformance.period_end <= end)
    rows = [[s.date.isoformat(), s.period_start.isoformat(), s.period_end.isoformat(), s.platform, s.source_platform, s.granularity,
             s.order_id, s.sku, s.product_ref, s.product_id, s.gross_sales, s.discounts, s.refunds, s.net_sales, s.taxes, s.orders,
             s.units_sold, s.returned_units, s.cancelled_units, s.city, s.state, s.source_report] for s in db.scalars(q)]
    return cols, rows


def master_ads(db: Session, limit: int, start: date | None = None, end: date | None = None) -> Table:
    cols = ["Date", "Period start", "Period end", "Ad platform", "Granularity", "Account", "Campaign ID", "Campaign", "Ad group",
            "Ad", "Keyword", "Search term", "Product ref", "Impressions", "Clicks", "Spend", "Attributed orders", "Attributed revenue",
            "Attribution window", "Source report"]
    q = select(AdPerformance).order_by(AdPerformance.period_start.desc(), AdPerformance.id.desc()).limit(limit)
    if start and end:
        q = q.where(AdPerformance.period_start >= start, AdPerformance.period_end <= end)
    rows = [[a.date.isoformat(), a.period_start.isoformat(), a.period_end.isoformat(), a.ad_platform, a.granularity, a.account_id,
             a.campaign_id, a.campaign_name, a.ad_group_name, a.ad_name, a.keyword, a.search_term, a.product_ref, a.impressions,
             a.clicks, a.spend, a.attributed_orders, a.attributed_revenue, a.attribution_window, a.source_report] for a in db.scalars(q)]
    return cols, rows


def product_master(db: Session) -> Table:
    cols = ["Internal SKU", "Name", "Category", "Weight (g)", "Pack size", "MRP", "COGS", "GST %", "Bundle", "Status", "Identifiers"]
    rows = []
    for p in db.scalars(select(Product).order_by(Product.name)):
        rows.append([p.internal_sku, p.name, p.category, p.weight_grams, p.pack_size, p.mrp, p.cogs, p.gst_rate, "yes" if p.is_bundle else "no",
                     p.status, "; ".join(f"{i.id_type}={i.value}" for i in p.identifiers)])
    return cols, rows


def import_history(db: Session, limit: int = 2000) -> Table:
    cols = ["Uploaded at", "File", "Sheet", "Platform", "Report type", "Status", "Report start", "Report end", "Total", "Inserted",
            "Updated", "Unchanged", "Skipped", "Failed", "Uploaded by", "Checksum"]
    q = select(ImportRecord).order_by(ImportRecord.uploaded_at.desc()).limit(limit)
    rows = [[i.uploaded_at.isoformat(timespec="seconds"), i.archive_path, i.sheet_name, i.source_platform, i.report_type, i.status,
             i.report_start.isoformat() if i.report_start else None, i.report_end.isoformat() if i.report_end else None,
             i.total_records, i.inserted_records, i.updated_records, i.unchanged_records, i.skipped_records, i.failed_records,
             i.uploaded_by, i.checksum[:12]] for i in db.scalars(q)]
    return cols, rows


def default_windows(db: Session, today: date, fy_month: int) -> dict[str, tuple[date, date]]:
    end = latest_data_date(db) or today
    start_all = earliest_data_date(db) or end
    return {
        "day": (end - timedelta(days=89), end),
        "week": (end - timedelta(weeks=52), end),
        "month": (periods.add_months(date(end.year, end.month, 1), -23), end),
        "quarter": (periods.add_months(periods.quarter_start(end, True, fy_month), -21), end),
        "year": (periods.fiscal_year_start(start_all, fy_month), end),
        "fytd": (periods.fiscal_year_start(end, fy_month), end),
        "as_of": (end, end),
    }
