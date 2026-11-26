"""Registry of report sources, sales channels and advertising platforms.

A *source platform* is the system a report was downloaded from (e.g. Amazon
Seller Central). A *sales channel* is where an order actually happened
(e.g. Amazon, Shopify). An *advertising platform* is where money was spent on
ads (e.g. Meta Ads). Meta/Google ads may drive sales to any channel, so their
destination channel is resolved through configurable campaign rules.

New marketplaces (Blinkit, Zepto, Meesho, ...) are added here plus a
processor/template — no schema change is required.
"""
from __future__ import annotations

SOURCE_PLATFORMS: dict[str, dict] = {
    "amazon_ads": {"label": "Amazon Advertising", "kind": "ads", "sales_channel": "amazon", "ad_platform": "amazon_ads"},
    "amazon_seller": {"label": "Amazon Seller Central", "kind": "sales", "sales_channel": "amazon"},
    "flipkart_ads": {"label": "Flipkart Advertising", "kind": "ads", "sales_channel": "flipkart", "ad_platform": "flipkart_ads"},
    "flipkart_seller": {"label": "Flipkart Seller Hub", "kind": "sales", "sales_channel": "flipkart"},
    "shopify": {"label": "Shopify", "kind": "sales", "sales_channel": "shopify"},
    "meta_ads": {"label": "Meta Ads", "kind": "ads", "sales_channel": None, "ad_platform": "meta_ads"},
    "google_ads": {"label": "Google Ads", "kind": "ads", "sales_channel": None, "ad_platform": "google_ads"},
    "instamart": {"label": "Swiggy Instamart", "kind": "both", "sales_channel": "instamart", "ad_platform": "instamart_ads"},
}

SALES_CHANNELS: dict[str, str] = {
    "amazon": "Amazon",
    "flipkart": "Flipkart",
    "shopify": "Shopify",
    "instamart": "Swiggy Instamart",
}

AD_PLATFORMS: dict[str, str] = {
    "amazon_ads": "Amazon Ads",
    "flipkart_ads": "Flipkart Ads",
    "instamart_ads": "Instamart Ads",
    "meta_ads": "Meta Ads",
    "google_ads": "Google Ads",
}

# Ad platforms whose spend is always tied to a single marketplace.
AD_PLATFORM_DEFAULT_CHANNEL: dict[str, str] = {
    "amazon_ads": "amazon",
    "flipkart_ads": "flipkart",
    "instamart_ads": "instamart",
}

UNASSIGNED_CHANNEL = "unassigned"

# Platform dashboards shown in the UI (sales channels + standalone ad platforms)
PLATFORM_DASHBOARDS: dict[str, dict] = {
    "amazon": {"label": "Amazon", "sales_channel": "amazon", "ad_platforms": ["amazon_ads"]},
    "flipkart": {"label": "Flipkart", "sales_channel": "flipkart", "ad_platforms": ["flipkart_ads"]},
    "shopify": {"label": "Shopify", "sales_channel": "shopify", "ad_platforms": []},
    "instamart": {"label": "Swiggy Instamart", "sales_channel": "instamart", "ad_platforms": ["instamart_ads"]},
    "meta_ads": {"label": "Meta Ads", "sales_channel": None, "ad_platforms": ["meta_ads"]},
    "google_ads": {"label": "Google Ads", "sales_channel": None, "ad_platforms": ["google_ads"]},
}

# Product identifier types and the channel they belong to.
IDENTIFIER_TYPES: dict[str, dict] = {
    "amazon_asin": {"label": "Amazon ASIN", "channel": "amazon"},
    "amazon_seller_sku": {"label": "Amazon seller SKU", "channel": "amazon"},
    "flipkart_fsn": {"label": "Flipkart FSN", "channel": "flipkart"},
    "flipkart_sku": {"label": "Flipkart SKU", "channel": "flipkart"},
    "shopify_product_id": {"label": "Shopify product ID", "channel": "shopify"},
    "shopify_variant_id": {"label": "Shopify variant ID", "channel": "shopify"},
    "shopify_sku": {"label": "Shopify SKU", "channel": "shopify"},
    "instamart_product_id": {"label": "Instamart product ID", "channel": "instamart"},
    "instamart_item_code": {"label": "Instamart external item code", "channel": "instamart"},
    "ean": {"label": "EAN / barcode", "channel": None},
}


def sales_channel_for_source(source: str) -> str | None:
    return SOURCE_PLATFORMS.get(source, {}).get("sales_channel")
