"""Standard data structures that every platform report is mapped onto.

``FIELDS`` lists the standard fields per dataset with their value type. The
manual mapping UI is generated from this, and the mapping engine uses the
types to parse values.

``GRANULARITIES`` lists the reporting levels per dataset in priority order.
When several levels exist for the same platform and period, analytics use the
first level available (e.g. campaign-level totals rather than search-term
totals) so that the same activity is never counted twice.
"""
from __future__ import annotations

# value types: date | datetime | str | int | number | money | percent | bool
FIELDS: dict[str, dict[str, dict]] = {
    "ad_performance": {
        "date": {"type": "date", "label": "Date"},
        "period_start": {"type": "date", "label": "Reporting start"},
        "period_end": {"type": "date", "label": "Reporting end"},
        "account_id": {"type": "str", "label": "Account ID"},
        "account_name": {"type": "str", "label": "Account name"},
        "campaign_id": {"type": "str", "label": "Campaign ID"},
        "campaign_name": {"type": "str", "label": "Campaign name"},
        "campaign_status": {"type": "str", "label": "Campaign status"},
        "campaign_type": {"type": "str", "label": "Campaign type"},
        "ad_group_id": {"type": "str", "label": "Ad group / ad set ID"},
        "ad_group_name": {"type": "str", "label": "Ad group / ad set name"},
        "ad_id": {"type": "str", "label": "Ad ID"},
        "ad_name": {"type": "str", "label": "Ad name"},
        "product_ref": {"type": "str", "label": "Advertised product (ASIN/SKU/ID)"},
        "keyword": {"type": "str", "label": "Keyword / targeting"},
        "match_type": {"type": "str", "label": "Match type"},
        "search_term": {"type": "str", "label": "Search term"},
        "targeting_type": {"type": "str", "label": "Targeting type"},
        "impressions": {"type": "number", "label": "Impressions"},
        "clicks": {"type": "number", "label": "Clicks"},
        "spend": {"type": "money", "label": "Advertising spend"},
        "attributed_orders": {"type": "number", "label": "Attributed orders"},
        "attributed_units": {"type": "number", "label": "Attributed units"},
        "attributed_revenue": {"type": "money", "label": "Attributed revenue"},
        "new_to_brand_orders": {"type": "number", "label": "New-to-brand orders"},
        "attribution_window": {"type": "str", "label": "Attribution window"},
        "currency": {"type": "str", "label": "Currency"},
        "sales_channel": {"type": "str", "label": "Destination sales channel"},
    },
    "sales_performance": {
        "date": {"type": "date", "label": "Date"},
        "period_start": {"type": "date", "label": "Period start"},
        "period_end": {"type": "date", "label": "Period end"},
        "order_id": {"type": "str", "label": "Order ID"},
        "order_line_id": {"type": "str", "label": "Order line ID"},
        "product_ref": {"type": "str", "label": "Product identifier (ASIN/FSN/SKU/ID)"},
        "sku": {"type": "str", "label": "SKU"},
        "product_name_raw": {"type": "str", "label": "Product name (as reported)"},
        "order_status": {"type": "str", "label": "Order status"},
        "gross_sales": {"type": "money", "label": "Gross sales"},
        "discounts": {"type": "money", "label": "Discounts"},
        "refunds": {"type": "money", "label": "Refunds"},
        "net_sales": {"type": "money", "label": "Net sales"},
        "taxes": {"type": "money", "label": "Taxes"},
        "shipping_charged": {"type": "money", "label": "Shipping charged"},
        "orders": {"type": "number", "label": "Orders"},
        "units_sold": {"type": "number", "label": "Units sold"},
        "unit_price": {"type": "money", "label": "Unit price (used to derive gross sales)"},
        "returned_units": {"type": "number", "label": "Returned units"},
        "cancelled_units": {"type": "number", "label": "Cancelled units"},
        "sessions": {"type": "number", "label": "Sessions"},
        "city": {"type": "str", "label": "City"},
        "state": {"type": "str", "label": "State"},
        "country": {"type": "str", "label": "Country"},
        "currency": {"type": "str", "label": "Currency"},
        "customer_ref": {"type": "str", "label": "Customer reference (hashed, never stored raw)"},
    },
    "inventory_snapshots": {
        "snapshot_date": {"type": "date", "label": "Snapshot date"},
        "product_ref": {"type": "str", "label": "Product identifier"},
        "sku": {"type": "str", "label": "SKU"},
        "product_name_raw": {"type": "str", "label": "Product name (as reported)"},
        "warehouse": {"type": "str", "label": "Warehouse / fulfilment centre"},
        "city": {"type": "str", "label": "City"},
        "available_qty": {"type": "number", "label": "Available inventory"},
        "reserved_qty": {"type": "number", "label": "Reserved inventory"},
        "in_transit_qty": {"type": "number", "label": "In-transit inventory"},
        "damaged_qty": {"type": "number", "label": "Damaged inventory"},
        "out_of_stock": {"type": "bool", "label": "Out of stock"},
    },
    "financial_transactions": {
        "transaction_date": {"type": "date", "label": "Transaction date"},
        "settlement_date": {"type": "date", "label": "Settlement date"},
        "transaction_id": {"type": "str", "label": "Transaction ID"},
        "transaction_type": {"type": "str", "label": "Transaction type"},
        "order_id": {"type": "str", "label": "Order ID"},
        "product_ref": {"type": "str", "label": "Product identifier"},
        "sku": {"type": "str", "label": "SKU"},
        "revenue": {"type": "money", "label": "Revenue"},
        "product_cost": {"type": "money", "label": "Product cost"},
        "marketplace_commission": {"type": "money", "label": "Marketplace commission"},
        "shipping_charges": {"type": "money", "label": "Shipping charges"},
        "fulfilment_charges": {"type": "money", "label": "Fulfilment charges"},
        "packaging_cost": {"type": "money", "label": "Packaging cost"},
        "advertising_cost": {"type": "money", "label": "Advertising cost"},
        "other_deductions": {"type": "money", "label": "Other deductions"},
        "refunds": {"type": "money", "label": "Refunds"},
        "taxes": {"type": "money", "label": "Taxes"},
        "settlement_amount": {"type": "money", "label": "Settlement amount"},
        "currency": {"type": "str", "label": "Currency"},
    },
}

# The date field that anchors each dataset (copied into period_start/end for daily data)
DATE_FIELD = {
    "ad_performance": "date",
    "sales_performance": "date",
    "inventory_snapshots": "snapshot_date",
    "financial_transactions": "transaction_date",
}

# Columns of each fact table that hold platform values (for upsert / merge)
CHANNEL_COLUMN = {
    "ad_performance": None,
    "sales_performance": "platform",
    "inventory_snapshots": "platform",
    "financial_transactions": "platform",
}

GRANULARITIES: dict[str, list[dict]] = {
    "ad_performance": [
        {"key": "campaign", "label": "Campaign", "dims": ["campaign"]},
        {"key": "ad_group", "label": "Ad group / ad set", "dims": ["campaign", "ad_group"]},
        {"key": "ad", "label": "Ad", "dims": ["campaign", "ad_group", "ad"]},
        {"key": "product", "label": "Advertised product", "dims": ["campaign", "product"]},
        {"key": "keyword", "label": "Keyword / targeting", "dims": ["campaign", "keyword"]},
        {"key": "search_term", "label": "Search term", "dims": ["campaign", "keyword", "search_term"]},
        {"key": "account", "label": "Account total", "dims": []},
    ],
    "sales_performance": [
        {"key": "order_line", "label": "Order line", "dims": ["order", "product", "city"]},
        {"key": "product_daily", "label": "Product × day", "dims": ["product"]},
        {"key": "product_period", "label": "Product × period", "dims": ["product"]},
        {"key": "city_daily", "label": "City × day", "dims": ["city"]},
        {"key": "city_product_daily", "label": "City × product × day", "dims": ["city", "product"]},
        {"key": "channel_daily", "label": "Channel total × day", "dims": []},
        # Traffic-only rows (sessions) never compete with sales rows.
        {"key": "traffic_daily", "label": "Traffic (sessions) × day", "dims": [], "traffic_only": True},
    ],
    "inventory_snapshots": [
        {"key": "warehouse_product", "label": "Warehouse × product", "dims": ["product", "warehouse"]},
        {"key": "product", "label": "Product", "dims": ["product"]},
    ],
    "financial_transactions": [
        {"key": "transaction", "label": "Transaction", "dims": ["order", "product"]},
        {"key": "settlement_summary", "label": "Settlement summary", "dims": []},
    ],
}

NON_NEGATIVE_TYPES = {"number"}  # money can legitimately be negative (refunds/adjustments)


def granularity_keys(dataset: str) -> list[str]:
    return [g["key"] for g in GRANULARITIES[dataset]]


def dataset_labels() -> dict[str, str]:
    return {
        "ad_performance": "Advertising performance",
        "sales_performance": "Sales performance",
        "inventory_snapshots": "Inventory",
        "financial_transactions": "Financial & settlement",
    }
