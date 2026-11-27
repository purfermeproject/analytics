"""Business settings stored in ``app_settings`` (editable in the Settings page)."""
from __future__ import annotations

import copy

from sqlalchemy.orm import Session

from .models import AppSetting

DEFAULTS: dict[str, object] = {
    # Conversion rates to INR for reports in other currencies, e.g. {"USD": 84.1}
    "fx_rates": {},
    "financial_rules": {
        # which sales value is "revenue" in KPIs: net_sales (after discounts/refunds) or gross_sales
        "revenue_basis": "net_sales",
        # GST: when prices include GST and the report has no tax column, revenue ex-GST
        # is computed with the product's GST rate (or default_gst_rate). None = unknown.
        "default_gst_rate": None,
        "channels": {
            "amazon": {"prices_include_gst": True, "realisation_pct": None},
            "flipkart": {"prices_include_gst": True, "realisation_pct": None},
            "shopify": {"prices_include_gst": True, "realisation_pct": None},
            # Instamart reports consumer sales; brand revenue = consumer sales x realisation %.
            "instamart": {"prices_include_gst": True, "realisation_pct": None},
        },
        # cost lines that must be present for profitability to be "final" rather than provisional
        "require_settlements_for": ["amazon", "flipkart"],
    },
    "inventory": {"velocity_window_days": 30, "lead_time_days": 15, "safety_stock_days": 7, "low_cover_days": 15},
    "reporting": {"fiscal_year_start_month": 4, "timezone": "Asia/Kolkata", "currency": "INR", "week_starts_on": "monday"},
    "attribution": {"show_blended_roas": True},
    "sheets": {"spreadsheet_id": None, "auto_sync": True},
    "retention": {"raw_file_days": None, "audit_log_days": None},
    # Ad wallets: GST charged on ad spend and the wallet balance before the first month with data
    "ad_wallets": {p: {"gst_rate": 18.0, "opening_balance": 0.0}
                   for p in ("amazon_ads", "flipkart_ads", "instamart_ads", "meta_ads", "google_ads")},
}


def get_setting(db: Session, key: str):
    row = db.get(AppSetting, key)
    default = copy.deepcopy(DEFAULTS.get(key))
    if row is None:
        return default
    if isinstance(default, dict) and isinstance(row.value, dict):
        merged = default
        for k, v in row.value.items():
            if isinstance(v, dict) and isinstance(merged.get(k), dict):
                merged[k] = {**merged[k], **v}
            else:
                merged[k] = v
        return merged
    return row.value


def set_setting(db: Session, key: str, value, user: str | None = None) -> None:
    row = db.get(AppSetting, key)
    if row is None:
        db.add(AppSetting(key=key, value=value, updated_by=user))
    else:
        row.value = value
        row.updated_by = user
    db.commit()


def all_settings(db: Session) -> dict:
    return {k: get_setting(db, k) for k in DEFAULTS}
