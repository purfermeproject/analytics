"""KPI formulas. Every ratio is computed from aggregated base values (never by
averaging daily ratios). Missing inputs give ``None`` (unavailable), never 0.
Division by zero gives ``None``."""
from __future__ import annotations

import math


def safe_div(n, d, mult: float = 1.0):
    if n is None or d is None:
        return None
    try:
        if d == 0 or (isinstance(d, float) and math.isnan(d)) or (isinstance(n, float) and math.isnan(n)):
            return None
    except TypeError:
        return None
    return n / d * mult


def total(values) -> float | None:
    """Sum that returns None when every value is missing."""
    vals = [v for v in values if v is not None and not (isinstance(v, float) and math.isnan(v))]
    return float(sum(vals)) if vals else None


def pct_change(cur, prev):
    if cur is None or prev is None or prev == 0:
        return None
    return (cur - prev) / abs(prev) * 100


def ad_metrics(t: dict) -> dict:
    spend, imp, clk = t.get("spend"), t.get("impressions"), t.get("clicks")
    orders, rev = t.get("attributed_orders"), t.get("attributed_revenue")
    return {
        "spend": spend, "impressions": imp, "clicks": clk,
        "attributed_orders": orders, "attributed_units": t.get("attributed_units"),
        "attributed_revenue": rev, "new_to_brand_orders": t.get("new_to_brand_orders"),
        "ctr": safe_div(clk, imp, 100),          # Clicks / Impressions × 100
        "cpc": safe_div(spend, clk),             # Spend / Clicks
        "cpm": safe_div(spend, imp, 1000),       # Spend / Impressions × 1000
        "cvr": safe_div(orders, clk, 100),       # Attributed orders / Clicks × 100
        "cpo": safe_div(spend, orders),          # Spend / Attributed orders
        "roas": safe_div(rev, spend),            # Attributed revenue / Spend
        "acos": safe_div(spend, rev, 100),       # Spend / Attributed revenue × 100
    }


def sales_metrics(t: dict, revenue_basis: str = "net_sales") -> dict:
    gross, net = t.get("gross_sales"), t.get("net_sales")
    revenue = net if revenue_basis == "net_sales" else gross
    if revenue is None:
        revenue = gross if revenue_basis == "net_sales" else net
    orders, units = t.get("orders"), t.get("units_sold")
    return {
        "gross_revenue": gross, "net_revenue": net, "revenue": revenue,
        "discounts": t.get("discounts"), "refunds": t.get("refunds"), "taxes": t.get("taxes"),
        "orders": orders, "units_sold": units,
        "returned_units": t.get("returned_units"), "cancelled_units": t.get("cancelled_units"),
        "sessions": t.get("sessions"),
        "aov": safe_div(revenue, orders),                         # Revenue / Orders
        "asp": safe_div(revenue, units),                          # Revenue / Units
        "return_rate": safe_div(t.get("returned_units"), units, 100),
        "cancellation_rate": safe_div(t.get("cancelled_units"), units, 100),
        "session_conversion_rate": safe_div(orders, t.get("sessions"), 100),
    }


def blended_metrics(revenue, ad_spend) -> dict:
    return {
        "tacos": safe_div(ad_spend, revenue, 100),  # Ad spend / Total channel revenue × 100
        "mer": safe_div(revenue, ad_spend),          # Total revenue / Total ad spend
    }


def stock_cover(available, avg_daily_sales):
    return safe_div(available, avg_daily_sales)
