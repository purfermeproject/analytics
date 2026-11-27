"""Simple ad spend & recharge dashboard: spend, results, GST, recharges and wallet balance
per advertising platform per month.

* A report row is counted in the month of its period start (same rule as the Excel tracker).
* Reporting levels are never added together (campaign vs ad set vs search term) — the
  standard granularity selection from :mod:`kpi.data` is used.
* Wallet balance = opening balance + all recharges − all spend incl. GST, cumulative from the
  first month that has any spend or recharge (not only from the months on screen).
"""
from __future__ import annotations

from datetime import date

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import AdPerformance, Recharge
from ..platforms import AD_PLATFORMS
from ..settings_store import get_setting
from .data import AD_MEASURES, Filters, load_ads
from .metrics import safe_div
from .periods import add_months, month_end

CORE_PLATFORMS = ["amazon_ads", "flipkart_ads", "instamart_ads", "meta_ads"]


def _month(d: date) -> date:
    return date(d.year, d.month, 1)


def _f(v):
    return None if v is None or (isinstance(v, float) and v != v) else float(v)


def ad_spend_dashboard(db: Session, first: date | None = None, last: date | None = None) -> dict:
    wallets = get_setting(db, "ad_wallets") or {}
    lo_ads = db.scalar(select(func.min(AdPerformance.period_start)))
    hi_ads = db.scalar(select(func.max(AdPerformance.period_start)))
    lo_rc = db.scalar(select(func.min(Recharge.recharge_date)))
    hi_rc = db.scalar(select(func.max(Recharge.recharge_date)))
    starts = [d for d in (lo_ads, lo_rc) if d]
    ends = [d for d in (hi_ads, hi_rc) if d]
    data_start = _month(min(starts)) if starts else None
    if last is None:
        last = _month(max(ends)) if ends else _month(date.today())
    if first is None:
        first = add_months(last, -5)
    first, last = _month(first), _month(last)
    if first > last:
        first, last = last, first

    # --- spend & results by platform x month (from the very first month, for wallet balances)
    calc_start = min(d for d in (data_start, first) if d)
    by_pm: dict[tuple[str, date], dict] = {}
    if lo_ads:
        ads = load_ads(db, Filters(calc_start, month_end(max(last, _month(hi_ads)))))
        if not ads.empty:
            ads = ads.assign(month=ads["period_start"].map(_month))
            g = ads.groupby(["ad_platform", "month"])[AD_MEASURES].sum(min_count=1)
            for (p, m), r in g.iterrows():
                by_pm[(p, m)] = {k: _f(r[k]) for k in AD_MEASURES}
    rc: dict[tuple[str, date], float] = {}
    for p, d, amt in db.execute(select(Recharge.ad_platform, Recharge.recharge_date, Recharge.amount)):
        rc[(p, _month(d))] = rc.get((p, _month(d)), 0.0) + float(amt)

    present = {p for p, _ in by_pm} | {p for p, _ in rc}
    platforms = CORE_PLATFORMS + sorted(p for p in present if p not in CORE_PLATFORMS)

    months_all, m = [], calc_start
    while m <= last:
        months_all.append(m)
        m = add_months(m, 1)
    shown = [m for m in months_all if m >= first]

    out_platforms = []
    month_totals = {m: {"spend": 0.0, "spend_incl_gst": 0.0, "recharged": 0.0, "orders": None, "revenue": None, "has_data": False} for m in shown}
    for p in platforms:
        w = wallets.get(p, {})
        rate = float(w.get("gst_rate") if w.get("gst_rate") is not None else 18.0)
        balance = float(w.get("opening_balance") or 0.0)
        rows = []
        tot = {k: None for k in ("spend", "impressions", "clicks", "orders", "revenue", "gst", "spend_incl_gst", "recharged")}
        any_data = False
        for m in months_all:
            v = by_pm.get((p, m), {})
            spend = v.get("spend") or 0.0
            gst = spend * rate / 100
            recharged = rc.get((p, m), 0.0)
            balance += recharged - spend - gst
            if m < first:
                continue
            has = bool(v) or recharged > 0
            any_data = any_data or has
            row = {
                "month": m, "has_data": has, "spend": v.get("spend"), "impressions": v.get("impressions"), "clicks": v.get("clicks"),
                "orders": v.get("attributed_orders"), "revenue": v.get("attributed_revenue"),
                "roas": safe_div(v.get("attributed_revenue"), v.get("spend")), "cpc": safe_div(v.get("spend"), v.get("clicks")),
                "ctr": safe_div(v.get("clicks"), v.get("impressions"), 100), "cost_per_order": safe_div(v.get("spend"), v.get("attributed_orders")),
                "gst": gst if v else None, "spend_incl_gst": spend + gst if v else None, "recharged": recharged or None,
                "wallet_balance": balance,
            }
            rows.append(row)
            for k_out, k_in in (("spend", "spend"), ("impressions", "impressions"), ("clicks", "clicks"), ("orders", "orders"), ("revenue", "revenue"),
                                ("gst", "gst"), ("spend_incl_gst", "spend_incl_gst"), ("recharged", "recharged")):
                if row[k_in] is not None:
                    tot[k_out] = (tot[k_out] or 0.0) + row[k_in]
            mt = month_totals[m]
            mt["spend"] += spend
            mt["spend_incl_gst"] += spend + gst
            mt["recharged"] += recharged
            if row["orders"] is not None:
                mt["orders"] = (mt["orders"] or 0.0) + row["orders"]
            if row["revenue"] is not None:
                mt["revenue"] = (mt["revenue"] or 0.0) + row["revenue"]
            mt["has_data"] = mt["has_data"] or has
            mt[p] = row["spend"]
        out_platforms.append({
            "key": p, "label": AD_PLATFORMS.get(p, p), "gst_rate": rate, "opening_balance": float(w.get("opening_balance") or 0.0),
            "has_data": any_data, "rows": rows,
            "totals": {**tot, "roas": safe_div(tot["revenue"], tot["spend"]), "cpc": safe_div(tot["spend"], tot["clicks"]),
                       "cost_per_order": safe_div(tot["spend"], tot["orders"])},
            "wallet_balance": balance,
        })
    def _sum(k):
        vals = [p["totals"][k] for p in out_platforms if p["totals"][k] is not None]
        return float(sum(vals)) if vals else None
    t = {k: _sum(k) for k in ("spend", "orders", "revenue", "gst", "spend_incl_gst", "recharged")}
    t["roas"] = safe_div(t["revenue"], t["spend"])
    t["wallet_balance"] = sum(p["wallet_balance"] for p in out_platforms)
    return {
        "from": first, "to": last, "data_from": data_start,
        "platforms": out_platforms,
        "months": [{**{k: (v if isinstance(v, bool) or v is None or k in ("orders", "revenue") else (v or None)) for k, v in month_totals[m].items()}, "month": m,
                    "roas": safe_div(month_totals[m]["revenue"], month_totals[m]["spend"])} for m in shown],
        "totals": t,
        "notes": ["ROAS uses each platform's own attributed revenue, so it is best compared within a platform over time.",
                  "Wallet balance = opening balance + recharges − spend incl. GST, from the first month with data."],
    }


def recharges_frame(db: Session) -> pd.DataFrame:
    rows = db.execute(select(Recharge.recharge_date, Recharge.ad_platform, Recharge.amount, Recharge.payment_mode, Recharge.reference,
                             Recharge.notes)).all()
    return pd.DataFrame(rows, columns=["date", "ad_platform", "amount", "payment_mode", "reference", "notes"])
