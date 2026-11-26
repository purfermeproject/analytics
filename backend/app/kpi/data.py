"""Load fact data for analytics with filters, channel attribution rules and
reporting-level (granularity) selection.

The selection rule guarantees that one underlying activity is never counted
twice: for every platform/account and every day (or report period) only the
highest-priority reporting level available is used — e.g. campaign-level rows
rather than the sum of campaign + search-term rows; order lines rather than
order lines + product summaries.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ingestion.datasets import GRANULARITIES
from ..models import (
    AdPerformance,
    CampaignChannelRule,
    FinancialTransaction,
    InventorySnapshot,
    Product,
    SalesPerformance,
)
from ..platforms import AD_PLATFORM_DEFAULT_CHANNEL, UNASSIGNED_CHANNEL

SALES_MEASURES = ["gross_sales", "discounts", "refunds", "net_sales", "taxes", "shipping_charged", "orders", "units_sold",
                  "returned_units", "cancelled_units", "sessions"]
AD_MEASURES = ["impressions", "clicks", "spend", "attributed_orders", "attributed_units", "attributed_revenue", "new_to_brand_orders"]
FIN_MEASURES = ["revenue", "product_cost", "marketplace_commission", "shipping_charges", "fulfilment_charges", "packaging_cost",
                "advertising_cost", "other_deductions", "refunds", "taxes", "settlement_amount"]


@dataclass
class Filters:
    start: date
    end: date
    channels: list[str] | None = None
    ad_platforms: list[str] | None = None
    product_ids: list[int] | None = None
    categories: list[str] | None = None
    notes: list[str] = field(default_factory=list)

    def shifted(self, start: date, end: date) -> "Filters":
        return Filters(start, end, self.channels, self.ad_platforms, self.product_ids, self.categories)


def _frame(db: Session, stmt, columns: list[str]) -> pd.DataFrame:
    rows = db.execute(stmt).all()
    df = pd.DataFrame(rows, columns=columns)
    return df


def products_frame(db: Session) -> pd.DataFrame:
    cols = ["id", "internal_sku", "name", "category", "weight_grams", "pack_size", "mrp", "cogs", "gst_rate", "is_bundle", "status"]
    return _frame(db, select(*[getattr(Product, c) for c in cols]), cols).set_index("id", drop=False)


def product_scope(db: Session, f: Filters) -> list[int] | None:
    """Product IDs matching product/category filters (None = no product filter)."""
    if not f.product_ids and not f.categories:
        return None
    q = select(Product.id)
    if f.product_ids:
        q = q.where(Product.id.in_(f.product_ids))
    if f.categories:
        q = q.where(Product.category.in_(f.categories))
    return list(db.scalars(q)) or [-1]


def _period_clause(model, f: Filters):
    # Daily rows inside the window, plus range rows fully contained in it.
    return [model.period_start >= f.start, model.period_end <= f.end]


def select_granularity(df: pd.DataFrame, dataset: str, key_cols: list[str], require_dim: str | None = None) -> pd.DataFrame:
    if df.empty:
        return df
    grans = [g for g in GRANULARITIES[dataset] if not g.get("traffic_only") and (require_dim is None or require_dim in g["dims"])]
    rank = {g["key"]: i for i, g in enumerate(grans)}
    df = df[df["granularity"].isin(list(rank))].copy()
    if df.empty:
        return df
    df["_rank"] = df["granularity"].map(rank)
    keys = [c for c in key_cols if c in df.columns]
    for c in keys:
        df[c] = df[c].fillna("")
    daily = df[df["is_daily"]].copy()
    ranged = df[~df["is_daily"]].copy()
    if not daily.empty:
        daily = daily[daily["_rank"] == daily.groupby(keys + ["period_start"])["_rank"].transform("min")]
    if not ranged.empty:
        ranged = ranged[ranged["_rank"] == ranged.groupby(keys + ["period_start", "period_end"])["_rank"].transform("min")]
        if not daily.empty:
            drop = []
            for gkey, grp in ranged.groupby(keys + ["period_start", "period_end"]):
                kvals, ps, pe = gkey[:-2], gkey[-2], gkey[-1]
                m = (daily["period_start"] >= ps) & (daily["period_start"] <= pe)
                for c, v in zip(keys, kvals):
                    m &= daily[c] == v
                if m.any():
                    drop.extend(grp.index)
            ranged = ranged.drop(index=drop)
    return pd.concat([daily, ranged]).drop(columns=["_rank"])


# --------------------------------------------------------------------------- sales
SALES_COLS = ["id", "source_platform", "granularity", "period_start", "period_end", "is_daily", "date", "platform", "order_id",
              "product_id", "product_ref", "sku", "product_name_raw", "city", "state", "customer_hash", *SALES_MEASURES]


def load_sales_raw(db: Session, f: Filters) -> pd.DataFrame:
    q = select(*[getattr(SalesPerformance, c) for c in SALES_COLS]).where(*_period_clause(SalesPerformance, f))
    if f.channels:
        q = q.where(SalesPerformance.platform.in_(f.channels))
    scope = product_scope(db, f)
    if scope is not None:
        q = q.where(SalesPerformance.product_id.in_(scope))
    df = _frame(db, q, SALES_COLS)
    for c in SALES_MEASURES:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def load_sales(db: Session, f: Filters, require_dim: str | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Returns (sales rows at the selected reporting level, traffic rows)."""
    raw = load_sales_raw(db, f)
    if f.product_ids or f.categories:
        require_dim = require_dim or "product"
    traffic = raw[raw["granularity"] == "traffic_daily"]
    return select_granularity(raw, "sales_performance", ["source_platform", "platform"], require_dim), traffic


# --------------------------------------------------------------------------- advertising
AD_COLS = ["id", "source_platform", "granularity", "period_start", "period_end", "is_daily", "date", "ad_platform", "sales_channel",
           "account_id", "campaign_id", "campaign_name", "campaign_status", "campaign_type", "ad_group_id", "ad_group_name",
           "ad_id", "ad_name", "keyword", "match_type", "search_term", "product_id", "product_ref", "attribution_window", *AD_MEASURES]


def channel_rules(db: Session) -> list[CampaignChannelRule]:
    return list(db.scalars(select(CampaignChannelRule).where(CampaignChannelRule.is_active.is_(True))
                           .order_by(CampaignChannelRule.priority, CampaignChannelRule.id)))


def resolve_channels(df: pd.DataFrame, rules: list[CampaignChannelRule]) -> pd.Series:
    assigned = pd.Series([None] * len(df), index=df.index, dtype=object)
    names = df["campaign_name"].fillna("").astype(str)
    for rule in rules:
        mask = (df["ad_platform"] == rule.ad_platform) & assigned.isna()
        if rule.match_type == "campaign_id":
            mask &= df["campaign_id"].fillna("").astype(str) == rule.pattern
        elif rule.match_type == "name_contains":
            mask &= names.str.lower().str.contains(rule.pattern.lower(), regex=False)
        elif rule.match_type == "name_regex":
            try:
                mask &= names.str.contains(rule.pattern, flags=re.IGNORECASE, regex=True)
            except re.error:
                continue
        elif rule.match_type == "account_id":
            mask &= df["account_id"].fillna("").astype(str) == rule.pattern
        elif rule.match_type != "all":
            continue
        assigned[mask] = rule.sales_channel
    default = df["ad_platform"].map(AD_PLATFORM_DEFAULT_CHANNEL)
    return assigned.fillna(df["sales_channel"]).fillna(default).fillna(UNASSIGNED_CHANNEL)


def load_ads(db: Session, f: Filters, require_dim: str | None = None, granularity: str | None = None) -> pd.DataFrame:
    q = select(*[getattr(AdPerformance, c) for c in AD_COLS]).where(*_period_clause(AdPerformance, f))
    if f.ad_platforms:
        q = q.where(AdPerformance.ad_platform.in_(f.ad_platforms))
    scope = product_scope(db, f)
    if scope is not None:
        q = q.where(AdPerformance.product_id.in_(scope))
        require_dim = "product"
    if granularity:
        q = q.where(AdPerformance.granularity == granularity)
    df = _frame(db, q, AD_COLS)
    for c in AD_MEASURES:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    if df.empty:
        df["channel"] = pd.Series(dtype=object)
        return df
    df["channel"] = resolve_channels(df, channel_rules(db))
    if f.channels:
        df = df[df["channel"].isin(f.channels)]
    if granularity:
        return df
    return select_granularity(df, "ad_performance", ["source_platform", "ad_platform", "account_id"], require_dim)


# --------------------------------------------------------------------------- inventory & finance
INV_COLS = ["id", "source_platform", "granularity", "snapshot_date", "platform", "product_id", "product_ref", "sku", "product_name_raw",
            "warehouse", "city", "available_qty", "reserved_qty", "in_transit_qty", "damaged_qty", "out_of_stock"]


def load_inventory(db: Session, f: Filters, lookback_start: date | None = None) -> pd.DataFrame:
    q = select(*[getattr(InventorySnapshot, c) for c in INV_COLS]).where(InventorySnapshot.snapshot_date <= f.end)
    if lookback_start:
        q = q.where(InventorySnapshot.snapshot_date >= lookback_start)
    if f.channels:
        q = q.where(InventorySnapshot.platform.in_(f.channels))
    scope = product_scope(db, f)
    if scope is not None:
        q = q.where(InventorySnapshot.product_id.in_(scope))
    df = _frame(db, q, INV_COLS)
    for c in ("available_qty", "reserved_qty", "in_transit_qty", "damaged_qty"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


FIN_COLS = ["id", "source_platform", "granularity", "transaction_date", "settlement_date", "platform", "order_id", "product_id", "sku",
            "transaction_type", *FIN_MEASURES]


def load_financials(db: Session, f: Filters) -> pd.DataFrame:
    q = select(*[getattr(FinancialTransaction, c) for c in FIN_COLS]).where(
        FinancialTransaction.period_start >= f.start, FinancialTransaction.period_end <= f.end)
    if f.channels:
        q = q.where(FinancialTransaction.platform.in_(f.channels))
    scope = product_scope(db, f)
    if scope is not None:
        q = q.where(FinancialTransaction.product_id.in_(scope))
    df = _frame(db, q, FIN_COLS)
    for c in FIN_MEASURES:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


# --------------------------------------------------------------------------- aggregation helpers
def sums(df: pd.DataFrame, cols: list[str]) -> dict:
    out = {}
    for c in cols:
        if df.empty or c not in df.columns:
            out[c] = None
            continue
        v = df[c].sum(min_count=1)
        out[c] = None if pd.isna(v) else float(v)
    return out


def group_sums(df: pd.DataFrame, by: list[str] | str, cols: list[str]) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=([by] if isinstance(by, str) else by) + cols)
    present = [c for c in cols if c in df.columns]
    g = df.groupby(by, dropna=False)[present].sum(min_count=1)
    return g.reset_index()
