"""Business analytics built on the KPI formulas and the granularity-safe data loaders.

Every function returns JSON-ready dicts. ``None`` always means *unavailable*
(no source data) — it is never silently turned into 0.

Attribution rules
-----------------
* Actual sales revenue comes only from sales reports (Shopify orders,
  marketplace sales reports). Advertising-attributed revenue is kept separate
  and is never added to sales revenue.
* Ad platforms may claim the same order, so a cross-platform "blended ROAS" is
  flagged as not de-duplicated; MER (total revenue / total ad spend) is the
  primary cross-platform efficiency metric.
* Meta / Google spend is attributed to a sales channel only via configured
  campaign rules; otherwise it is reported as "unassigned".
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import (
    AdPerformance,
    FinancialTransaction,
    ImportRecord,
    InventorySnapshot,
    PerformanceTarget,
    SalesPerformance,
)
from ..platforms import AD_PLATFORMS, PLATFORM_DASHBOARDS, SALES_CHANNELS, SOURCE_PLATFORMS, UNASSIGNED_CHANNEL
from ..settings_store import get_setting
from . import periods
from .data import (
    AD_MEASURES,
    FIN_MEASURES,
    SALES_MEASURES,
    Filters,
    group_sums,
    load_ads,
    load_financials,
    load_inventory,
    load_sales,
    products_frame,
    sums,
)
from .metrics import ad_metrics, blended_metrics, pct_change, safe_div, sales_metrics

CHANNEL_LABELS = {**SALES_CHANNELS, UNASSIGNED_CHANNEL: "Unassigned"}


def clean(obj):
    if isinstance(obj, dict):
        return {str(k): clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        f = float(obj)
        return None if math.isnan(f) or math.isinf(f) else round(f, 4)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, (date, pd.Timestamp)):
        return obj.isoformat() if not isinstance(obj, pd.Timestamp) else obj.date().isoformat()
    if obj is pd.NaT:
        return None
    return obj


@dataclass
class Ctx:
    db: Session
    basis: str
    fin: dict
    inv: dict
    fy_month: int
    show_blended_roas: bool

    @classmethod
    def load(cls, db: Session) -> "Ctx":
        fin = get_setting(db, "financial_rules")
        rep = get_setting(db, "reporting")
        return cls(db, fin.get("revenue_basis", "net_sales"), fin, get_setting(db, "inventory"),
                   int(rep.get("fiscal_year_start_month", 4)), bool(get_setting(db, "attribution").get("show_blended_roas", True)))


def _revenue_col(basis: str) -> str:
    return "net_sales" if basis == "net_sales" else "gross_sales"


def _row_revenue(df: pd.DataFrame, basis: str) -> pd.Series:
    if df.empty:
        return pd.Series(dtype=float)
    primary, other = (df["net_sales"], df["gross_sales"]) if basis == "net_sales" else (df["gross_sales"], df["net_sales"])
    return primary.where(primary.notna(), other)


# --------------------------------------------------------------------------- summaries
def summary(ctx: Ctx, f: Filters) -> dict:
    sales, traffic = load_sales(ctx.db, f)
    s = sums(sales, SALES_MEASURES)
    s_rev = _row_revenue(sales, ctx.basis)
    t_sessions = sums(traffic, ["sessions"])["sessions"]
    if t_sessions is not None:
        s["sessions"] = (s["sessions"] or 0) + t_sessions
    sm = sales_metrics(s, ctx.basis)
    sm["revenue"] = None if s_rev.empty or s_rev.isna().all() else float(s_rev.sum())
    sm["aov"] = safe_div(sm["revenue"], sm["orders"])
    sm["asp"] = safe_div(sm["revenue"], sm["units_sold"])
    ads = load_ads(ctx.db, f)
    am = ad_metrics(sums(ads, AD_MEASURES))
    out = {**sm, **am, **blended_metrics(sm["revenue"], am["spend"])}
    out["sales_sources"] = sorted(sales["source_platform"].unique().tolist()) if not sales.empty else []
    out["ad_sources"] = sorted(ads["ad_platform"].unique().tolist()) if not ads.empty else []
    out["attribution_windows"] = sorted({w for w in ads.get("attribution_window", pd.Series(dtype=object)).dropna().unique()}) if not ads.empty else []
    return out


KPI_KEYS = ["revenue", "gross_revenue", "net_revenue", "orders", "units_sold", "aov", "asp", "spend", "impressions", "clicks",
            "ctr", "cpc", "cpm", "cvr", "cpo", "attributed_revenue", "attributed_orders", "roas", "acos", "mer", "tacos",
            "return_rate", "cancellation_rate", "sessions", "session_conversion_rate", "new_to_brand_orders"]


def kpi_compare(cur: dict, prev: dict, keys: list[str]) -> dict:
    return {k: {"value": cur.get(k), "previous": prev.get(k), "change_pct": pct_change(cur.get(k), prev.get(k))} for k in keys}


# --------------------------------------------------------------------------- time series
def _bucketize(df: pd.DataFrame, grain: str, fy_month: int, fiscal: bool) -> tuple[pd.DataFrame, int]:
    if df.empty:
        return df.assign(bucket=pd.Series(dtype=object)), 0
    bs = df["period_start"].map(lambda d: periods.bucket_start(d, grain, fy_month, fiscal))
    be = df["period_end"].map(lambda d: periods.bucket_start(d, grain, fy_month, fiscal))
    fits = bs == be
    out = df[fits].copy()
    out["bucket"] = bs[fits]
    return out, int((~fits).sum())


def bucket_list(start: date, end: date, grain: str, fy_month: int, fiscal: bool) -> list[date]:
    out, d = [], periods.bucket_start(start, grain, fy_month, fiscal)
    while d <= end:
        out.append(d)
        if grain == "day":
            d += timedelta(days=1)
        elif grain == "week":
            d += timedelta(days=7)
        elif grain == "month":
            d = periods.add_months(d, 1)
        elif grain == "quarter":
            d = periods.add_months(d, 3)
        else:
            d = periods.add_months(d, 12)
    return out


def timeseries(ctx: Ctx, f: Filters, grain: str | None = None, fiscal: bool = True, sales=None, ads=None) -> dict:
    grain = grain or periods.auto_grain(f.start, f.end)
    if sales is None:
        sales, _ = load_sales(ctx.db, f)
    if ads is None:
        ads = load_ads(ctx.db, f)
    sb, s_excl = _bucketize(sales, grain, ctx.fy_month, fiscal)
    ab, a_excl = _bucketize(ads, grain, ctx.fy_month, fiscal)
    if not sb.empty:
        sb["_rev"] = _row_revenue(sb, ctx.basis)
    sg = sb.groupby("bucket")[["_rev", "orders", "units_sold", "gross_sales", "net_sales"]].sum(min_count=1) if not sb.empty else pd.DataFrame()
    ag = ab.groupby("bucket")[AD_MEASURES].sum(min_count=1) if not ab.empty else pd.DataFrame()
    rows = []
    for b in bucket_list(f.start, f.end, grain, ctx.fy_month, fiscal):
        srow = sg.loc[b] if b in sg.index else None
        arow = ag.loc[b] if b in ag.index else None
        rev = None if srow is None or pd.isna(srow["_rev"]) else float(srow["_rev"])
        t = {m: (None if arow is None or pd.isna(arow[m]) else float(arow[m])) for m in AD_MEASURES}
        am = ad_metrics(t)
        rows.append({
            "bucket": b, "label": periods.bucket_label(b, grain, ctx.fy_month, fiscal), "revenue": rev,
            "orders": None if srow is None or pd.isna(srow["orders"]) else float(srow["orders"]),
            "units_sold": None if srow is None or pd.isna(srow["units_sold"]) else float(srow["units_sold"]),
            "spend": am["spend"], "attributed_revenue": am["attributed_revenue"], "impressions": am["impressions"],
            "clicks": am["clicks"], "attributed_orders": am["attributed_orders"], "roas": am["roas"], "ctr": am["ctr"],
            "cpc": am["cpc"], "cvr": am["cvr"], "acos": am["acos"], **blended_metrics(rev, am["spend"]),
        })
    notes = []
    if s_excl or a_excl:
        notes.append(f"{s_excl + a_excl} records cover a reporting period longer than one {grain} and are included in totals "
                     f"but not in this {grain}-level trend.")
    return {"grain": grain, "series": rows, "notes": notes}


# --------------------------------------------------------------------------- breakdowns
def channel_breakdown(ctx: Ctx, f: Filters, sales=None, ads=None) -> list[dict]:
    if sales is None:
        sales, _ = load_sales(ctx.db, f)
    if ads is None:
        ads = load_ads(ctx.db, f)
    if not sales.empty:
        sales = sales.assign(_rev=_row_revenue(sales, ctx.basis))
    sg = group_sums(sales, "platform", ["_rev", "orders", "units_sold", "gross_sales", "net_sales", "returned_units"]).set_index("platform") if not sales.empty else pd.DataFrame()
    ag = group_sums(ads, "channel", AD_MEASURES).set_index("channel") if not ads.empty else pd.DataFrame()
    total_rev = float(sales["_rev"].sum()) if not sales.empty and sales["_rev"].notna().any() else None
    channels = list(dict.fromkeys(list(sg.index) + list(ag.index)))
    out = []
    for ch in channels:
        rev = float(sg.loc[ch, "_rev"]) if ch in sg.index and pd.notna(sg.loc[ch, "_rev"]) else None
        t = {m: (float(ag.loc[ch, m]) if ch in ag.index and pd.notna(ag.loc[ch, m]) else None) for m in AD_MEASURES}
        am = ad_metrics(t)
        out.append({
            "channel": ch, "label": CHANNEL_LABELS.get(ch, ch), "revenue": rev,
            "orders": float(sg.loc[ch, "orders"]) if ch in sg.index and pd.notna(sg.loc[ch, "orders"]) else None,
            "units_sold": float(sg.loc[ch, "units_sold"]) if ch in sg.index and pd.notna(sg.loc[ch, "units_sold"]) else None,
            "share_pct": safe_div(rev, total_rev, 100), "spend": am["spend"], "attributed_revenue": am["attributed_revenue"],
            "roas": am["roas"], "ctr": am["ctr"], "cpc": am["cpc"], "cvr": am["cvr"],
            "tacos": blended_metrics(rev, am["spend"])["tacos"], "mer": blended_metrics(rev, am["spend"])["mer"],
        })
    return sorted(out, key=lambda r: -(r["revenue"] or 0))


def ad_platform_breakdown(ctx: Ctx, f: Filters, ads=None) -> list[dict]:
    if ads is None:
        ads = load_ads(ctx.db, f)
    if ads.empty:
        return []
    g = group_sums(ads, "ad_platform", AD_MEASURES)
    total_spend = float(ads["spend"].sum()) if ads["spend"].notna().any() else None
    out = []
    for _, r in g.iterrows():
        t = {m: (None if pd.isna(r[m]) else float(r[m])) for m in AD_MEASURES}
        am = ad_metrics(t)
        dest = ads[ads["ad_platform"] == r["ad_platform"]].groupby("channel")["spend"].sum(min_count=1)
        windows = sorted(ads.loc[ads["ad_platform"] == r["ad_platform"], "attribution_window"].dropna().unique().tolist())
        out.append({"ad_platform": r["ad_platform"], "label": AD_PLATFORMS.get(r["ad_platform"], r["ad_platform"]), **am,
                     "spend_share_pct": safe_div(am["spend"], total_spend, 100), "attribution_windows": windows,
                     "destination_spend": {k: (None if pd.isna(v) else float(v)) for k, v in dest.items()}})
    return sorted(out, key=lambda r: -(r["spend"] or 0))


def geo_breakdown(ctx: Ctx, f: Filters) -> list[dict]:
    sales, _ = load_sales(ctx.db, f, require_dim="city")
    if sales.empty:
        return []
    sales = sales.assign(_rev=_row_revenue(sales, ctx.basis), city=sales["city"].fillna("Unknown"))
    g = group_sums(sales, ["platform", "city"], ["_rev", "orders", "units_sold"])
    g = g.rename(columns={"_rev": "revenue"}).sort_values("revenue", ascending=False)
    return g.head(100).to_dict("records")


# --------------------------------------------------------------------------- products
def _product_sales(ctx: Ctx, f: Filters) -> pd.DataFrame:
    sales, _ = load_sales(ctx.db, f, require_dim="product")
    if sales.empty:
        return sales
    sales = sales.assign(_rev=_row_revenue(sales, ctx.basis))
    sales["pkey"] = sales["product_id"].map(lambda v: f"p:{int(v)}" if pd.notna(v) else None)
    sales["pkey"] = sales["pkey"].fillna("ref:" + sales["product_ref"].fillna(sales["sku"]).fillna(sales["product_name_raw"]).fillna("unknown").astype(str))
    return sales


def products(ctx: Ctx, f: Filters) -> dict:
    prods = products_frame(ctx.db)
    days = (f.end - f.start).days + 1
    cur = _product_sales(ctx, f)
    pf = f.shifted(*periods.comparison_period(f.start, f.end))
    prev = _product_sales(ctx, pf)
    ads = load_ads(ctx.db, f, require_dim="product")
    ads = ads[ads["product_id"].notna()] if not ads.empty else ads
    inv = inventory(ctx, f)["by_product"]
    inv_map = {r["product_id"]: r for r in inv if r.get("product_id") is not None}
    if cur.empty and ads.empty:
        return {"products": [], "notes": ["No product-level sales data in this period."]}
    rows = {}
    if not cur.empty:
        for pkey, grp in cur.groupby("pkey"):
            pid = int(grp["product_id"].iloc[0]) if pd.notna(grp["product_id"].iloc[0]) else None
            p = prods.loc[pid] if pid is not None and pid in prods.index else None
            s = sums(grp, ["_rev", "units_sold", "orders", "returned_units", "net_sales", "gross_sales", "taxes"])
            by_platform = {ch: {"revenue": (None if pd.isna(g["_rev"].sum(min_count=1)) else float(g["_rev"].sum(min_count=1))),
                                "units_sold": (None if pd.isna(g["units_sold"].sum(min_count=1)) else float(g["units_sold"].sum(min_count=1)))}
                           for ch, g in grp.groupby("platform")}
            cogs = float(p["cogs"]) * s["units_sold"] if p is not None and pd.notna(p["cogs"]) and s["units_sold"] is not None else None
            rows[pkey] = {
                "key": pkey, "product_id": pid, "name": p["name"] if p is not None else (grp["product_name_raw"].dropna().iloc[0] if grp["product_name_raw"].notna().any() else pkey.split(":", 1)[1]),
                "internal_sku": p["internal_sku"] if p is not None else None, "category": p["category"] if p is not None else None,
                "is_bundle": bool(p["is_bundle"]) if p is not None else None, "mapped": p is not None,
                "revenue": s["_rev"], "units_sold": s["units_sold"], "orders": s["orders"], "returned_units": s["returned_units"],
                "return_rate": safe_div(s["returned_units"], s["units_sold"], 100), "by_platform": by_platform,
                "cogs": cogs, "gross_profit": (s["_rev"] - cogs) if (s["_rev"] is not None and cogs is not None) else None,
                "sales_velocity": safe_div(s["units_sold"], days),
            }
    prev_rev = prev.groupby("pkey")["_rev"].sum(min_count=1).to_dict() if not prev.empty else {}
    if not ads.empty:
        for pid, grp in ads.groupby("product_id"):
            pkey = f"p:{int(pid)}"
            am = ad_metrics(sums(grp, AD_MEASURES))
            if pkey not in rows:
                p = prods.loc[int(pid)] if int(pid) in prods.index else None
                rows[pkey] = {"key": pkey, "product_id": int(pid), "name": p["name"] if p is not None else pkey, "internal_sku": p["internal_sku"] if p is not None else None,
                              "category": p["category"] if p is not None else None, "mapped": p is not None, "revenue": None, "units_sold": None}
            rows[pkey].update({"ad_spend": am["spend"], "attributed_revenue": am["attributed_revenue"], "roas": am["roas"],
                               "ad_cvr": am["cvr"], "ad_clicks": am["clicks"]})
    for pkey, r in rows.items():
        r.setdefault("ad_spend", None)
        r.setdefault("roas", None)
        r["previous_revenue"] = None if pd.isna(prev_rev.get(pkey, np.nan)) else float(prev_rev[pkey])
        r["growth_pct"] = pct_change(r.get("revenue"), r["previous_revenue"])
        gp = r.get("gross_profit")
        r["contribution_after_direct_ads"] = (gp - (r["ad_spend"] or 0)) if gp is not None else None
        iv = inv_map.get(r.get("product_id"))
        r["available_inventory"] = iv["available_qty"] if iv else None
        r["days_of_cover"] = iv["days_of_cover"] if iv else None
    out = sorted(rows.values(), key=lambda r: -(r.get("revenue") or 0))
    notes = ["Advertising spend is shown only where the report identifies the advertised product. Campaign-level spend is not "
             "allocated to products.", "Gross profit = revenue (as reported) − units × COGS; marketplace fees are in Profitability."]
    unmapped = [r for r in out if not r.get("mapped")]
    if unmapped:
        notes.append(f"{len(unmapped)} product identifiers are not linked to the Product Master.")
    return {"products": out, "notes": notes}


# --------------------------------------------------------------------------- campaigns
LEVEL_KEYS = {
    "campaign": ["campaign_name"],
    "ad_group": ["campaign_name", "ad_group_name"],
    "ad": ["campaign_name", "ad_group_name", "ad_name"],
    "keyword": ["campaign_name", "ad_group_name", "keyword", "match_type"],
    "search_term": ["campaign_name", "ad_group_name", "keyword", "match_type", "search_term"],
    "product": ["campaign_name", "ad_group_name", "product_ref"],
}


def _campaign_groups(df: pd.DataFrame, level: str) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame()
    df = df.copy()
    df["campaign_key"] = df["campaign_id"].where(df["campaign_id"].notna() & (df["campaign_id"] != ""), df["campaign_name"]).fillna("")
    keys = ["ad_platform", "campaign_key"] + [k for k in LEVEL_KEYS[level] if k != "campaign_name"]
    for k in keys:
        df[k] = df[k].fillna("")
    g = df.groupby(keys, dropna=False)
    agg = g[AD_MEASURES].sum(min_count=1)
    agg["campaign_name"] = g["campaign_name"].agg(lambda s: s.dropna().iloc[-1] if s.notna().any() else "")
    agg["channel"] = g["channel"].agg(lambda s: s.mode().iloc[0] if not s.mode().empty else UNASSIGNED_CHANNEL)
    agg["campaign_status"] = g["campaign_status"].agg(lambda s: s.dropna().iloc[-1] if s.notna().any() else None)
    agg["campaign_type"] = g["campaign_type"].agg(lambda s: s.dropna().iloc[-1] if s.notna().any() else None)
    return agg.reset_index()


def _targets(db: Session) -> dict[str, PerformanceTarget]:
    return {t.ad_platform: t for t in db.scalars(select(PerformanceTarget))}


def indicators(m: dict, prev: dict | None, t: PerformanceTarget | None) -> list[dict]:
    """Performance flags — evaluated only for targets the user configured for this platform."""
    if t is None:
        return []
    out = []
    spend = m.get("spend") or 0
    enough = t.min_spend_for_evaluation is None or spend >= t.min_spend_for_evaluation
    if not enough:
        return []
    if t.min_cvr is not None and m.get("clicks") and (m.get("cvr") or 0) < t.min_cvr:
        out.append({"code": "high_spend_low_conversions", "label": "High spend, low conversions", "severity": "high"})
    if t.max_acos is not None and m.get("acos") is not None and m["acos"] > t.max_acos:
        out.append({"code": "high_acos", "label": "ACOS above target", "severity": "medium"})
    if t.min_ctr is not None and m.get("ctr") is not None and m["ctr"] < t.min_ctr:
        out.append({"code": "low_ctr", "label": "Low CTR", "severity": "low"})
    if t.max_cpc is not None and m.get("cpc") is not None and m["cpc"] > t.max_cpc:
        out.append({"code": "high_cpc", "label": "CPC above target", "severity": "low"})
    if prev:
        if t.roas_decline_pct is not None:
            ch = pct_change(m.get("roas"), prev.get("roas"))
            if ch is not None and ch <= -abs(t.roas_decline_pct):
                out.append({"code": "declining_roas", "label": f"ROAS down {abs(ch):.0f}%", "severity": "medium"})
        if t.cpc_increase_pct is not None:
            ch = pct_change(m.get("cpc"), prev.get("cpc"))
            if ch is not None and ch >= abs(t.cpc_increase_pct):
                out.append({"code": "increasing_cpc", "label": f"CPC up {ch:.0f}%", "severity": "low"})
    if t.target_roas is not None and m.get("roas") is not None:
        mult = t.scale_roas_multiplier or 1.0
        if m["roas"] >= t.target_roas * mult:
            out.append({"code": "scaling_potential", "label": "Scaling potential", "severity": "positive"})
    return out


def campaigns(ctx: Ctx, f: Filters, level: str = "campaign") -> dict:
    if level not in LEVEL_KEYS:
        raise ValueError(f"Unknown level {level}")
    pf = f.shifted(*periods.comparison_period(f.start, f.end))
    if level == "campaign":
        cur, prev = load_ads(ctx.db, f), load_ads(ctx.db, pf)
        cur = cur[cur["granularity"] != "account"] if not cur.empty else cur
        prev = prev[prev["granularity"] != "account"] if not prev.empty else prev
    else:
        cur, prev = load_ads(ctx.db, f, granularity=level), load_ads(ctx.db, pf, granularity=level)
    cg, pg = _campaign_groups(cur, level), _campaign_groups(prev, level)
    keys = ["ad_platform", "campaign_key"] + [k for k in LEVEL_KEYS[level] if k != "campaign_name"]
    prev_map = {}
    if not pg.empty:
        for _, r in pg.iterrows():
            prev_map[tuple(r[k] for k in keys)] = ad_metrics({m: (None if pd.isna(r[m]) else float(r[m])) for m in AD_MEASURES})
    targets = _targets(ctx.db)
    rows = []
    for _, r in (cg.iterrows() if not cg.empty else []):
        m = ad_metrics({k: (None if pd.isna(r[k]) else float(r[k])) for k in AD_MEASURES})
        pm = prev_map.get(tuple(r[k] for k in keys))
        row = {k: r[k] for k in keys + ["campaign_name", "channel", "campaign_status", "campaign_type"] if k in r}
        row.update(m)
        row["ad_platform_label"] = AD_PLATFORMS.get(r["ad_platform"], r["ad_platform"])
        row["channel_label"] = CHANNEL_LABELS.get(r["channel"], r["channel"])
        row["previous"] = {k: pm.get(k) for k in ("spend", "roas", "cpc", "ctr", "cvr")} if pm else None
        row["roas_change_pct"] = pct_change(m["roas"], pm["roas"]) if pm else None
        row["spend_change_pct"] = pct_change(m["spend"], pm["spend"]) if pm else None
        row["indicators"] = indicators(m, pm, targets.get(r["ad_platform"]))
        rows.append(row)
    rows.sort(key=lambda x: -(x.get("spend") or 0))
    configured = [k for k, t in targets.items() if any(getattr(t, a) is not None for a in
                  ("target_roas", "max_acos", "min_ctr", "min_cvr", "max_cpc", "roas_decline_pct", "cpc_increase_pct"))]
    notes = [] if configured else ["Performance indicators are off until you configure targets per ad platform in Settings."]
    available_levels = sorted(ctx.db.scalars(select(AdPerformance.granularity).where(
        AdPerformance.period_start >= f.start, AdPerformance.period_end <= f.end).distinct()))
    return {"level": level, "rows": rows, "notes": notes, "targets_configured_for": configured, "levels_with_data": available_levels}


# --------------------------------------------------------------------------- profitability
def _ex_gst(df: pd.DataFrame, rev: pd.Series, ctx: Ctx, prods: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Revenue excluding GST and a mask of rows where the GST basis is unknown."""
    if df.empty:
        return pd.Series(dtype=float), pd.Series(dtype=bool)
    chan_rules = ctx.fin.get("channels", {})
    inclusive = df["platform"].map(lambda c: bool(chan_rules.get(c, {}).get("prices_include_gst", True)))
    default_rate = ctx.fin.get("default_gst_rate")
    rate = df["product_id"].map(lambda p: prods.loc[int(p), "gst_rate"] if pd.notna(p) and int(p) in prods.index else np.nan)
    rate = pd.to_numeric(rate, errors="coerce")
    if default_rate is not None:
        rate = rate.fillna(float(default_rate))
    has_tax = df["taxes"].notna()
    ex = rev.copy()
    ex[inclusive & has_tax] = rev[inclusive & has_tax] - df.loc[inclusive & has_tax, "taxes"]
    by_rate = inclusive & ~has_tax & rate.notna()
    ex[by_rate] = rev[by_rate] / (1 + rate[by_rate] / 100)
    unknown = inclusive & ~has_tax & rate.isna() & rev.notna()
    # order-level taxes (e.g. Shopify) sit on the first line only: they are handled at order level
    return ex, unknown


def profitability(ctx: Ctx, f: Filters, by: str = "channel") -> dict:
    prods = products_frame(ctx.db)
    sales, _ = load_sales(ctx.db, f)
    ads = load_ads(ctx.db, f)
    fin = load_financials(ctx.db, f)
    notes: list[str] = []
    ad_costs = ad_platform_breakdown(ctx, f, ads=ads)
    if sales.empty:
        total_ads = sums(ads, ["spend"])["spend"]
        empty_totals = {k: None for k in ("revenue", "revenue_ex_gst", "net_realised_revenue", "cogs", "gross_profit", "gross_margin_pct",
                                          "contribution_margin", "contribution_margin_pct", "mer", "break_even_roas", "settlement_amount", "marketplace_commission", "fulfilment_charges",
                                          "shipping_charges", "packaging_cost", "other_deductions")}
        msg = ("No sales reports cover this period, so revenue, gross profit and contribution margin cannot be calculated. "
               "Upload Shopify orders or marketplace sales reports to complete the P&L.")
        roas = safe_div(sums(ads, ["attributed_revenue"])["attributed_revenue"], total_ads)
        return {"by": by, "rows": [], "totals": {**empty_totals, "ad_spend": total_ads, "roas": roas, "provisional": True} if total_ads is not None else None,
                "provisional": False, "no_sales": True, "ad_costs": ad_costs, "notes": [msg]}
    rev = _row_revenue(sales, ctx.basis)
    ex, unknown_gst = _ex_gst(sales, rev, ctx, prods)
    sales = sales.assign(_rev=rev, _rev_ex=ex, _gst_unknown=unknown_gst)
    cogs_unit = sales["product_id"].map(lambda p: prods.loc[int(p), "cogs"] if pd.notna(p) and int(p) in prods.index else np.nan)
    sales["_cogs"] = pd.to_numeric(cogs_unit, errors="coerce") * sales["units_sold"]
    key = "platform" if by == "channel" else "product_id"
    if by == "product":
        sales = sales[sales["product_id"].notna()]
    rows = []
    groups = sales.groupby(key, dropna=False)
    ad_by_channel = ads.groupby("channel")["spend"].sum(min_count=1).to_dict() if not ads.empty else {}
    attr_by_channel = ads.groupby("channel")["attributed_revenue"].sum(min_count=1).to_dict() if not ads.empty else {}
    fin_by_channel = fin.groupby("platform")[FIN_MEASURES].sum(min_count=1) if not fin.empty else pd.DataFrame()
    chan_rules = ctx.fin.get("channels", {})
    require_settlements = set(ctx.fin.get("require_settlements_for", []))
    for k, g in groups:
        reasons = []
        revenue = g["_rev"].sum(min_count=1)
        revenue = None if pd.isna(revenue) else float(revenue)
        rev_ex = g["_rev_ex"].sum(min_count=1)
        rev_ex = None if pd.isna(rev_ex) else float(rev_ex)
        if g["_gst_unknown"].any():
            reasons.append("GST rate unknown for some products (set product GST rates or a default rate)")
        units = g["units_sold"].sum(min_count=1)
        units_with_cogs = g.loc[g["_cogs"].notna(), "units_sold"].sum()
        cogs = g["_cogs"].sum(min_count=1)
        cogs = None if pd.isna(cogs) else float(cogs)
        coverage = safe_div(float(units_with_cogs), float(units) if pd.notna(units) else None, 100)
        if coverage is None or coverage < 99.99:
            reasons.append(f"COGS available for {coverage or 0:.0f}% of units")
        channel = k if by == "channel" else None
        realised = rev_ex
        if channel:
            pct = chan_rules.get(channel, {}).get("realisation_pct")
            if pct is not None and rev_ex is not None:
                realised = rev_ex * float(pct) / 100
            elif channel == "instamart":
                reasons.append("Instamart figures are consumer sales; set the brand realisation % in Settings")
        fees = {c: None for c in ("marketplace_commission", "fulfilment_charges", "shipping_charges", "packaging_cost", "other_deductions")}
        settlement = None
        if channel and channel in fin_by_channel.index:
            for c in fees:
                v = fin_by_channel.loc[channel, c]
                fees[c] = None if pd.isna(v) else abs(float(v))
            v = fin_by_channel.loc[channel, "settlement_amount"]
            settlement = None if pd.isna(v) else float(v)
        elif channel in require_settlements:
            reasons.append("Settlement / fee data missing for this period")
        if channel:
            rules = chan_rules.get(channel, {})
            orders = g["orders"].sum(min_count=1)
            if rules.get("payment_fee_pct") is not None and revenue is not None:
                fees["other_deductions"] = (fees["other_deductions"] or 0) + revenue * float(rules["payment_fee_pct"]) / 100
            if rules.get("shipping_cost_per_order") is not None and pd.notna(orders):
                fees["shipping_charges"] = (fees["shipping_charges"] or 0) + float(orders) * float(rules["shipping_cost_per_order"])
            if rules.get("packaging_cost_per_order") is not None and pd.notna(orders):
                fees["packaging_cost"] = (fees["packaging_cost"] or 0) + float(orders) * float(rules["packaging_cost_per_order"])
        ad_spend = ad_by_channel.get(channel) if channel else None
        ad_spend = None if ad_spend is None or pd.isna(ad_spend) else float(ad_spend)
        if by == "product":
            pads = ads[(ads["product_id"] == k)] if not ads.empty else ads
            ad_spend = float(pads["spend"].sum()) if not pads.empty and pads["spend"].notna().any() else None
        gross_profit = (realised - cogs) if realised is not None and cogs is not None else None
        fee_total = sum(v for v in fees.values() if v is not None)
        contribution = (gross_profit - fee_total - (ad_spend or 0)) if gross_profit is not None else None
        before_ads = (gross_profit - fee_total) if gross_profit is not None else None
        name = CHANNEL_LABELS.get(k, k) if by == "channel" else (prods.loc[int(k), "name"] if int(k) in prods.index else str(k))
        rows.append({
            "key": k if by == "channel" else int(k), "label": name, "revenue": revenue, "revenue_ex_gst": rev_ex,
            "net_realised_revenue": realised, "cogs": cogs, "gross_profit": gross_profit,
            "gross_margin_pct": safe_div(gross_profit, realised, 100), **fees, "ad_spend": ad_spend,
            "contribution_margin": contribution, "contribution_margin_pct": safe_div(contribution, realised, 100),
            "break_even_roas": safe_div(realised, before_ads) if before_ads and before_ads > 0 else None,
            "roas": safe_div(attr_by_channel.get(channel), ad_spend) if channel and pd.notna(attr_by_channel.get(channel, np.nan)) else None,
            "settlement_amount": settlement, "cogs_coverage_pct": coverage,
            "provisional": bool(reasons), "provisional_reasons": reasons,
        })
    if by == "channel" and UNASSIGNED_CHANNEL in ad_by_channel and pd.notna(ad_by_channel[UNASSIGNED_CHANNEL]):
        notes.append(f"₹{ad_by_channel[UNASSIGNED_CHANNEL]:,.0f} of ad spend is not mapped to a sales channel and is included only in the total "
                     "(configure campaign → channel rules in Settings).")
    totals = None
    if by == "channel":
        def tsum(col):
            vals = [r[col] for r in rows if r[col] is not None]
            return float(sum(vals)) if vals else None
        total_ads = sums(ads, ["spend"])["spend"]
        t = {c: tsum(c) for c in ("revenue", "revenue_ex_gst", "net_realised_revenue", "cogs", "gross_profit", "marketplace_commission",
                                  "fulfilment_charges", "shipping_charges", "packaging_cost", "other_deductions", "settlement_amount")}
        t["ad_spend"] = total_ads
        t["roas"] = safe_div(sums(ads, ["attributed_revenue"])["attributed_revenue"], total_ads)
        fee_total = sum(t[c] or 0 for c in ("marketplace_commission", "fulfilment_charges", "shipping_charges", "packaging_cost", "other_deductions"))
        t["contribution_margin"] = (t["gross_profit"] - fee_total - (total_ads or 0)) if t["gross_profit"] is not None else None
        t["gross_margin_pct"] = safe_div(t["gross_profit"], t["net_realised_revenue"], 100)
        t["contribution_margin_pct"] = safe_div(t["contribution_margin"], t["net_realised_revenue"], 100)
        t["mer"] = safe_div(t["revenue"], total_ads)
        before = (t["gross_profit"] - fee_total) if t["gross_profit"] is not None else None
        t["break_even_roas"] = safe_div(t["net_realised_revenue"], before) if before and before > 0 else None
        t["provisional"] = any(r["provisional"] for r in rows)
        totals = t
    notes.append("Fees are taken from settlement reports (absolute values). Costs not present in any report are not estimated "
                 "unless configured in Settings.")
    return {"by": by, "rows": sorted(rows, key=lambda r: -(r["revenue"] or 0)), "totals": totals, "ad_costs": ad_costs, "no_sales": False,
            "provisional": any(r["provisional"] for r in rows), "notes": notes}


# --------------------------------------------------------------------------- inventory
def inventory(ctx: Ctx, f: Filters) -> dict:
    window = int(ctx.inv.get("velocity_window_days", 30))
    lead, safety, low = int(ctx.inv.get("lead_time_days", 15)), int(ctx.inv.get("safety_stock_days", 7)), int(ctx.inv.get("low_cover_days", 15))
    inv = load_inventory(ctx.db, f, lookback_start=f.end - timedelta(days=max(window, 60)))
    if inv.empty:
        return {"by_product": [], "by_platform": [], "alerts": [], "notes": ["No inventory snapshots on or before the end date."]}
    prods = products_frame(ctx.db)
    inv["pkey"] = inv["product_id"].map(lambda v: f"p:{int(v)}" if pd.notna(v) else None).fillna("ref:" + inv["product_ref"].fillna(inv["sku"]).fillna("unknown").astype(str))
    latest_date = inv.groupby(["platform", "pkey"])["snapshot_date"].transform("max")
    latest = inv[inv["snapshot_date"] == latest_date]
    vf = f.shifted(f.end - timedelta(days=window - 1), f.end)
    sales = _product_sales(ctx, vf)
    vel = sales.groupby(["platform", "pkey"])["units_sold"].sum(min_count=1) if not sales.empty else pd.Series(dtype=float)
    oos_window = inv[inv["snapshot_date"] >= f.end - timedelta(days=window - 1)]
    daily_stock = oos_window.groupby(["platform", "pkey", "snapshot_date"])["available_qty"].sum(min_count=1).reset_index()
    rows = []
    for (plat, pkey), g in latest.groupby(["platform", "pkey"]):
        pid = int(g["product_id"].iloc[0]) if pd.notna(g["product_id"].iloc[0]) else None
        avail = g["available_qty"].sum(min_count=1)
        avail = None if pd.isna(avail) else float(avail)
        in_transit = g["in_transit_qty"].sum(min_count=1)
        units = vel.get((plat, pkey), np.nan)
        avg_daily = None if pd.isna(units) else float(units) / window
        cover = safe_div(avail, avg_daily)
        ds = daily_stock[(daily_stock["platform"] == plat) & (daily_stock["pkey"] == pkey)]
        oos_days = int((ds["available_qty"] <= 0).sum()) if not ds.empty else None
        reorder = None
        if avg_daily is not None and avail is not None:
            reorder = max(0.0, avg_daily * (lead + safety) - avail - (0 if pd.isna(in_transit) else float(in_transit)))
        status = "out_of_stock" if avail is not None and avail <= 0 else ("low" if cover is not None and cover < low else ("ok" if cover is not None else "no_sales_data"))
        name = prods.loc[pid, "name"] if pid is not None and pid in prods.index else (g["product_name_raw"].dropna().iloc[0] if g["product_name_raw"].notna().any() else pkey.split(":", 1)[1])
        rows.append({
            "platform": plat, "platform_label": CHANNEL_LABELS.get(plat, plat), "product_id": pid, "product_key": pkey, "name": name,
            "snapshot_date": g["snapshot_date"].iloc[0], "available_qty": avail,
            "reserved_qty": None if pd.isna(g["reserved_qty"].sum(min_count=1)) else float(g["reserved_qty"].sum(min_count=1)),
            "in_transit_qty": None if pd.isna(in_transit) else float(in_transit), "locations": int(g["warehouse"].nunique()),
            "units_sold_window": None if pd.isna(units) else float(units), "avg_daily_sales": avg_daily, "days_of_cover": cover,
            "out_of_stock_days": oos_days,
            "sell_through_pct": safe_div(None if pd.isna(units) else float(units), (float(units) + avail) if not pd.isna(units) and avail is not None else None, 100),
            "reorder_qty": reorder, "status": status,
        })
    by_product: dict = {}
    for r in rows:
        k = r["product_id"] if r["product_id"] is not None else r["product_key"]
        agg = by_product.setdefault(k, {"product_id": r["product_id"], "name": r["name"], "available_qty": 0.0, "avg_daily_sales": None, "platforms": 0})
        agg["available_qty"] += r["available_qty"] or 0
        if r["avg_daily_sales"] is not None:
            agg["avg_daily_sales"] = (agg["avg_daily_sales"] or 0) + r["avg_daily_sales"]
        agg["platforms"] += 1
    for agg in by_product.values():
        agg["days_of_cover"] = safe_div(agg["available_qty"], agg["avg_daily_sales"])
    alerts = [r for r in rows if r["status"] in ("out_of_stock", "low")]
    by_platform = []
    for plat, g in pd.DataFrame(rows).groupby("platform"):
        by_platform.append({"platform": plat, "label": CHANNEL_LABELS.get(plat, plat), "available_qty": float(g["available_qty"].sum()),
                            "skus": int(len(g)), "out_of_stock": int((g["status"] == "out_of_stock").sum()), "low_stock": int((g["status"] == "low").sum())})
    return {"rows": sorted(rows, key=lambda r: (r["status"] != "out_of_stock", r["status"] != "low", r["days_of_cover"] or 1e9)),
            "by_product": list(by_product.values()), "by_platform": by_platform, "alerts": alerts,
            "settings": {"velocity_window_days": window, "lead_time_days": lead, "safety_stock_days": safety, "low_cover_days": low},
            "notes": [f"Average daily sales use the last {window} days of product-level sales ending {f.end.isoformat()}."]}


# --------------------------------------------------------------------------- growth / comparisons
def growth(ctx: Ctx, f: Filters, grain: str = "month", fiscal: bool = True) -> dict:
    cur = timeseries(ctx, f, grain, fiscal)
    py = f.shifted(*periods.comparison_period(f.start, f.end, "previous_year"))
    prev_year = timeseries(ctx, py, grain, fiscal)
    series = []
    prev = None
    for i, r in enumerate(cur["series"]):
        ly = prev_year["series"][i] if i < len(prev_year["series"]) else None
        series.append({**r, "revenue_pop_pct": pct_change(r["revenue"], prev["revenue"] if prev else None),
                       "spend_pop_pct": pct_change(r["spend"], prev["spend"] if prev else None),
                       "revenue_last_year": ly["revenue"] if ly else None,
                       "revenue_yoy_pct": pct_change(r["revenue"], ly["revenue"] if ly else None)})
        prev = r
    return {"grain": grain, "series": series, "notes": cur["notes"], "comparisons": comparisons(ctx, f)}


def comparisons(ctx: Ctx, f: Filters) -> list[dict]:
    as_of = f.end
    defs = [
        ("day", "Day on day", (as_of, as_of)),
        ("week", "Week on week (week to date)", (as_of - timedelta(days=as_of.weekday()), as_of)),
        ("month", "Month on month (month to date)", (date(as_of.year, as_of.month, 1), as_of)),
        ("quarter", "Quarter on quarter (quarter to date)", (periods.quarter_start(as_of, True, ctx.fy_month), as_of)),
        ("year", "Year on year (financial year to date)", (periods.fiscal_year_start(as_of, ctx.fy_month), as_of)),
    ]
    out = []
    for key, label, (s, e) in defs:
        if key == "day":
            ps, pe = s - timedelta(days=1), e - timedelta(days=1)
        elif key == "week":
            ps, pe = s - timedelta(days=7), e - timedelta(days=7)
        elif key == "month":
            ps = periods.add_months(s, -1)
            pe = min(periods.add_months(e, -1), periods.month_end(ps))
        elif key == "quarter":
            ps = periods.add_months(s, -3)
            pe = periods.add_months(e, -3)
        else:
            ps, pe = periods.comparison_period(s, e, "previous_year")
        c, p = summary(ctx, f.shifted(s, e)), summary(ctx, f.shifted(ps, pe))
        out.append({"key": key, "label": label, "current_period": [s, e], "previous_period": [ps, pe],
                    "metrics": kpi_compare(c, p, ["revenue", "orders", "units_sold", "spend", "mer", "roas", "aov"]),
                    "available": c["revenue"] is not None or c["spend"] is not None})
    return out


# --------------------------------------------------------------------------- freshness
def freshness(db: Session) -> list[dict]:
    out = {}
    for model, dataset in ((SalesPerformance, "sales"), (AdPerformance, "advertising"), (InventorySnapshot, "inventory"),
                           (FinancialTransaction, "financial")):
        for src, latest, earliest in db.execute(select(model.source_platform, func.max(model.period_end), func.min(model.period_start))
                                                .group_by(model.source_platform)):
            o = out.setdefault(src, {"source_platform": src, "label": SOURCE_PLATFORMS.get(src, {}).get("label", src), "datasets": {}})
            o["datasets"][dataset] = {"latest": latest, "earliest": earliest}
    for src, last in db.execute(select(ImportRecord.source_platform, func.max(ImportRecord.committed_at))
                                .where(ImportRecord.status.in_(("committed", "partial"))).group_by(ImportRecord.source_platform)):
        if src in out:
            out[src]["last_import_at"] = last
    for o in out.values():
        o["latest_data_date"] = max((d["latest"] for d in o["datasets"].values() if d["latest"]), default=None)
    return sorted(out.values(), key=lambda o: o["label"])


# --------------------------------------------------------------------------- composite views
def overview(ctx: Ctx, f: Filters, compare: str = "previous_period") -> dict:
    ps, pe = periods.comparison_period(f.start, f.end, compare)
    pf = f.shifted(ps, pe)
    cur, prev = summary(ctx, f), summary(ctx, pf)
    prof_cur, prof_prev = profitability(ctx, f), profitability(ctx, pf)
    for name, src in (("cur", prof_cur), ("prev", prof_prev)):
        t = src.get("totals") or {}
        target = cur if name == "cur" else prev
        target["gross_profit"] = t.get("gross_profit")
        target["contribution_margin"] = t.get("contribution_margin")
        target["contribution_margin_pct"] = t.get("contribution_margin_pct")
    sales, _ = load_sales(ctx.db, f)
    ads = load_ads(ctx.db, f)
    prods = products(ctx, f)["products"]
    inv = inventory(ctx, f)
    notes = []
    if len(cur.get("ad_sources", [])) > 1:
        notes.append("Blended ROAS sums revenue claimed by each ad platform; platforms can claim the same order, so it is not "
                     "de-duplicated. Use MER for cross-platform efficiency.")
    if cur.get("attribution_windows") and len(cur["attribution_windows"]) > 1:
        notes.append("Attribution windows differ between platforms: " + ", ".join(cur["attribution_windows"]))
    if prof_cur.get("provisional"):
        notes.append("Profitability is provisional — see the Profitability page for missing cost data.")
    ranked = [p for p in prods if p.get("revenue") is not None]
    under = sorted([p for p in ranked if p.get("growth_pct") is not None], key=lambda p: p["growth_pct"])[:5]
    return {
        "period": {"start": f.start, "end": f.end, "compare_start": ps, "compare_end": pe, "compare_mode": compare},
        "kpis": kpi_compare(cur, prev, KPI_KEYS + ["gross_profit", "contribution_margin", "contribution_margin_pct"]),
        "roas_comparable": len(cur.get("ad_sources", [])) <= 1 or ctx.show_blended_roas,
        "timeseries": timeseries(ctx, f, sales=sales, ads=ads),
        "channels": channel_breakdown(ctx, f, sales=sales, ads=ads),
        "ad_platforms": ad_platform_breakdown(ctx, f, ads=ads),
        "top_products": ranked[:10],
        "underperforming_products": under,
        "product_profitability": sorted([p for p in prods if p.get("gross_profit") is not None], key=lambda p: -p["gross_profit"])[:10],
        "inventory": {"by_platform": inv["by_platform"], "alerts": inv["alerts"][:10]},
        "freshness": freshness(ctx.db),
        "notes": notes,
    }


def sales_view(ctx: Ctx, f: Filters, grain: str | None = None, compare: str = "previous_period") -> dict:
    ps, pe = periods.comparison_period(f.start, f.end, compare)
    cur, prev = summary(ctx, f), summary(ctx, f.shifted(ps, pe))
    sales, _ = load_sales(ctx.db, f)
    return {"period": {"start": f.start, "end": f.end, "compare_start": ps, "compare_end": pe},
            "kpis": kpi_compare(cur, prev, ["revenue", "gross_revenue", "net_revenue", "orders", "units_sold", "aov", "asp",
                                            "return_rate", "cancellation_rate", "sessions", "session_conversion_rate"]),
            "timeseries": timeseries(ctx, f, grain, sales=sales, ads=pd.DataFrame(columns=["period_start", "period_end", *AD_MEASURES])),
            "channels": channel_breakdown(ctx, f, sales=sales), "geography": geo_breakdown(ctx, f)}


def advertising_view(ctx: Ctx, f: Filters, grain: str | None = None, compare: str = "previous_period") -> dict:
    ps, pe = periods.comparison_period(f.start, f.end, compare)
    cur, prev = summary(ctx, f), summary(ctx, f.shifted(ps, pe))
    ads = load_ads(ctx.db, f)
    notes = []
    if len(cur.get("ad_sources", [])) > 1:
        notes.append("Attributed revenue is platform-reported and may double count orders claimed by several platforms. "
                     "MER uses actual sales revenue.")
    return {"period": {"start": f.start, "end": f.end, "compare_start": ps, "compare_end": pe},
            "kpis": kpi_compare(cur, prev, ["spend", "impressions", "clicks", "ctr", "cpc", "cpm", "attributed_orders", "cvr", "cpo",
                                            "attributed_revenue", "roas", "acos", "tacos", "mer", "new_to_brand_orders"]),
            "timeseries": timeseries(ctx, f, grain, ads=ads),
            "ad_platforms": ad_platform_breakdown(ctx, f, ads=ads),
            "channels": channel_breakdown(ctx, f, ads=ads), "notes": notes}


def platforms_view(ctx: Ctx, f: Filters) -> dict:
    pf = f.shifted(*periods.comparison_period(f.start, f.end))
    chan_cur = {r["channel"]: r for r in channel_breakdown(ctx, f)}
    chan_prev = {r["channel"]: r for r in channel_breakdown(ctx, pf)}
    adp = {r["ad_platform"]: r for r in ad_platform_breakdown(ctx, f)}
    prof = {r["key"]: r for r in profitability(ctx, f)["rows"]}
    inv = {r["platform"]: r for r in inventory(ctx, f)["by_platform"]}
    rows = []
    for key, meta in PLATFORM_DASHBOARDS.items():
        ch = meta["sales_channel"]
        if ch:
            c = chan_cur.get(ch, {})
            rows.append({"key": key, "label": meta["label"], "type": "sales_channel", "revenue": c.get("revenue"), "orders": c.get("orders"),
                         "spend": c.get("spend"), "attributed_revenue": c.get("attributed_revenue"), "roas": c.get("roas"), "mer": c.get("mer"),
                         "tacos": c.get("tacos"), "ctr": c.get("ctr"), "cpc": c.get("cpc"), "cvr": c.get("cvr"),
                         "contribution_margin": prof.get(ch, {}).get("contribution_margin"), "profit_provisional": prof.get(ch, {}).get("provisional"),
                         "available_inventory": inv.get(ch, {}).get("available_qty"),
                         "growth_pct": pct_change(c.get("revenue"), chan_prev.get(ch, {}).get("revenue"))})
        else:
            a = adp.get(meta["ad_platforms"][0], {})
            rows.append({"key": key, "label": meta["label"], "type": "ad_platform", "revenue": None, "orders": a.get("attributed_orders"),
                         "spend": a.get("spend"), "attributed_revenue": a.get("attributed_revenue"), "roas": a.get("roas"), "mer": None,
                         "tacos": None, "ctr": a.get("ctr"), "cpc": a.get("cpc"), "cvr": a.get("cvr"), "contribution_margin": None,
                         "available_inventory": None, "growth_pct": None, "destination_spend": a.get("destination_spend")})
    return {"rows": rows, "notes": ["Sales channels show actual sales; Meta Ads and Google Ads show platform-attributed results, "
                                    "which are not added to sales revenue. Ad spend per sales channel includes Meta/Google spend "
                                    "only where campaign → channel rules are configured."]}


def platform_detail(ctx: Ctx, f: Filters, key: str) -> dict:
    meta = PLATFORM_DASHBOARDS.get(key)
    if not meta:
        raise ValueError(f"Unknown platform {key}")
    if meta["sales_channel"]:
        pf = Filters(f.start, f.end, [meta["sales_channel"]], None, f.product_ids, f.categories)
    else:
        pf = Filters(f.start, f.end, None, meta["ad_platforms"], f.product_ids, f.categories)
    ov = overview(ctx, pf)
    if not meta["sales_channel"]:
        for k in ("revenue", "gross_revenue", "net_revenue", "orders", "units_sold", "aov", "asp", "mer", "tacos", "gross_profit",
                  "contribution_margin", "contribution_margin_pct", "return_rate", "cancellation_rate", "sessions", "session_conversion_rate"):
            ov["kpis"].pop(k, None)
        ov["top_products"] = ov["underperforming_products"] = ov["product_profitability"] = []
        ov["inventory"] = {"by_platform": [], "alerts": []}
        ov["channels"] = [c for c in ov["channels"] if c.get("spend") is not None]
    ov["platform"] = {"key": key, **meta}
    ov["campaigns"] = campaigns(ctx, pf)["rows"][:20]
    return ov
