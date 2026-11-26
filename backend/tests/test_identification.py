from datetime import date

import pytest

from app import samples
from app.ingestion.processors import platform_keywords
from app.ingestion.registry import load_builtin_templates
from app.ingestion.templates import detect_period, identify_sheet

from .helpers import csv_bytes, one_sheet, sheets_from

TEMPLATES = load_builtin_templates()


def ident(sheet):
    return identify_sheet(sheet, TEMPLATES, platform_keywords())


@pytest.mark.parametrize("zip_name,builder,expected", [
    ("SAMPLE_Amazon_October_2026.zip", samples.amazon_zip, {
        "Campaign_Report.xlsx": "amazon_ads_sp_campaign", "Search_Term_Report.xlsx": "amazon_ads_sp_search_term",
        "Advertised_Product_Report.xlsx": "amazon_ads_sp_advertised_product",
        "BusinessReport_2026-10-01_2026-10-31.csv": "amazon_seller_business_report_child_asin",
        "Inventory_Report_2026-10-31.txt": "amazon_seller_fba_inventory",
        "Settlement_Report_2026-10-01_2026-10-31.txt": "amazon_seller_settlement_flat_v2"}),
    ("SAMPLE_Shopify_October_2026.zip", samples.shopify_zip, {"Orders.csv": "shopify_orders_export", "Sessions_Report.csv": "shopify_sessions"}),
    ("SAMPLE_Meta_Ads_October_2026.zip", samples.meta_zip, {"Campaign_Report.xlsx": "meta_ads_campaign"}),
    ("SAMPLE_Google_Ads_October_2026.zip", samples.google_zip, {"Campaign report.csv": "google_ads_campaign"}),
    ("SAMPLE_Flipkart_October_2026.zip", samples.flipkart_zip, {"Sales_Report.xlsx": "flipkart_seller_sales_report"}),
    ("SAMPLE_Instamart_October_2026.zip", samples.instamart_zip, {"Sales_Report.xlsx": "instamart_sales_report",
                                                                  "Inventory_Report.xlsx": "instamart_inventory"}),
])
def test_known_formats_identified(zip_name, builder, expected):
    found = {}
    for sh in sheets_from(zip_name, builder()):
        r = ident(sh)
        if r.best:
            found[sh.file.filename] = r.best.template.key
    assert found == expected


def test_identification_does_not_rely_on_file_name():
    data = samples.shopify_orders_csv(date(2026, 10, 1), date(2026, 10, 3))
    r = ident(one_sheet("export_8f2a1.csv", data))
    assert r.best.template.key == "shopify_orders_export"


def test_unknown_report_is_not_guessed():
    data = csv_bytes([["Foo", "Bar", "Baz"], ["1", "2", "3"]])
    assert ident(one_sheet("mystery.csv", data)).best is None


def test_generic_template_requires_platform_name_in_path():
    data = samples.instamart_sales_xlsx(date(2026, 10, 1), date(2026, 10, 2))
    assert ident(one_sheet("Sales_Report.xlsx", data)).best is None
    assert ident(one_sheet("Instamart_Oct/Sales_Report.xlsx", data)).best.template.key == "instamart_sales_report"


def test_header_row_detected_below_preamble():
    data = samples.google_campaign_csv(date(2026, 10, 1), date(2026, 10, 5))
    r = ident(one_sheet("x.csv", data))
    assert r.best.template.key == "google_ads_campaign" and r.best.header_row == 2


@pytest.mark.parametrize("texts,expected", [
    (["BusinessReport-01-10-2026-31-10-2026.csv"], (date(2026, 10, 1), date(2026, 10, 31))),
    (["October 1, 2026 - October 31, 2026"], (date(2026, 10, 1), date(2026, 10, 31))),
    (["Amazon_October_2026.zip"], (date(2026, 10, 1), date(2026, 10, 31))),
    (["report_2026-11.csv"], (date(2026, 11, 1), date(2026, 11, 30))),
    (["no dates here"], None),
])
def test_period_detection(texts, expected):
    assert detect_period(texts) == expected
