from datetime import date

from app import samples
from app.ingestion.parse import parse_sheet

from .helpers import csv_bytes, one_sheet, template


def test_google_ads_preamble_and_total_rows():
    sheet = one_sheet("Campaign report.csv", samples.google_campaign_csv(date(2026, 10, 1), date(2026, 10, 3)))
    rep = parse_sheet(sheet, template("google_ads_campaign"))
    assert len(rep.records) == 3 and rep.skipped_rows == 1
    assert any("Summary/total row" in e["reason"] for e in rep.errors)
    assert all(r["impressions"] >= 1500 for r in rep.records)  # "1,234" style numbers parsed
    assert rep.period == (date(2026, 10, 1), date(2026, 10, 3))


def test_shopify_orders_counted_once_and_order_level_values_once():
    rows = [
        ["Name", "Email", "Financial Status", "Currency", "Shipping", "Taxes", "Created at", "Lineitem quantity", "Lineitem name",
         "Lineitem price", "Lineitem sku", "Lineitem discount", "Shipping City", "Cancelled at", "Refunded Amount"],
        ["#1001", "a@x.com", "paid", "INR", "50", "20", "2026-10-01 10:00:00 +0530", "2", "Cookies", "100", "CK", "10", "Pune", "", "0"],
        ["#1001", "a@x.com", "", "", "", "", "2026-10-01 10:00:00 +0530", "1", "PB", "300", "PB", "0", "", "", ""],
        ["#1002", "b@x.com", "paid", "INR", "0", "5", "2026-10-02 09:00:00 +0530", "1", "Cookies", "100", "CK", "0", "Delhi",
         "2026-10-02 12:00:00 +0530", "0"],
    ]
    rep = parse_sheet(one_sheet("orders.csv", csv_bytes(rows)), template("shopify_orders_export"), customer_hash_salt="s")
    recs = rep.records
    assert [r["orders"] for r in recs] == [1, 0, 1]
    assert [r["gross_sales"] for r in recs] == [200, 300, 100]
    assert recs[0]["net_sales"] == 190 and recs[1]["net_sales"] == 300
    assert sum(r["taxes"] or 0 for r in recs) == 25  # order-level taxes counted once
    assert recs[1]["city"] == "Pune"  # forward-filled from first line
    assert recs[2]["cancelled_units"] == 1 and recs[2]["net_sales"] == 0
    assert all("@" not in str(v) for r in recs for v in r.values())  # no raw email stored
    assert recs[0]["customer_hash"] == recs[1]["customer_hash"] != recs[2]["customer_hash"]
    assert len({r["record_key"] for r in recs}) == 3


def test_missing_required_columns_reported_not_crashing():
    rows = [["Campaign", "Impr."], ["X", "10"]]
    rep = parse_sheet(one_sheet("c.csv", csv_bytes(rows)), template("google_ads_campaign"))
    assert rep.records == [] and rep.report_issues and "Advertising spend" in rep.report_issues[0]


def test_missing_optional_columns_are_unavailable_not_zero():
    rows = [["Campaign", "Day", "Cost"], ["Brand", "2026-10-01", "100"]]
    rep = parse_sheet(one_sheet("c.csv", csv_bytes(rows)), template("google_ads_campaign"))
    assert rep.records[0]["spend"] == 100 and rep.records[0].get("impressions") is None


def test_invalid_values_have_row_numbers_and_reasons():
    rows = [["Campaign", "Day", "Cost", "Clicks"], ["A", "2026-10-01", "abc", "1"], ["B", "not a date", "5", "2"],
            ["C", "2026-10-02", "5", "-3"], ["D", "2026-10-03", "7", "2"]]
    rep = parse_sheet(one_sheet("c.csv", csv_bytes(rows)), template("google_ads_campaign"))
    errs = {e["row_number"]: e["reason"] for e in rep.row_errors}
    assert set(errs) == {2, 3, 4}
    assert "number" in errs[2] and "date" in errs[3] and "negative" in errs[4]
    assert [r["campaign_name"] for r in rep.records] == ["D"]


def test_in_file_duplicates_detected():
    rows = [["Campaign", "Day", "Cost"], ["A", "2026-10-01", "10"], ["A", "2026-10-01", "10"], ["A", "2026-10-01", "11"]]
    rep = parse_sheet(one_sheet("c.csv", csv_bytes(rows)), template("google_ads_campaign"))
    reasons = [e["reason"] for e in rep.errors]
    assert len(rep.records) == 1
    assert any("Exact duplicate" in r for r in reasons) and any("Conflicting duplicate" in r for r in reasons)


def test_foreign_currency_requires_rate():
    rows = [["Campaign", "Day", "Cost", "Currency code"], ["A", "2026-10-01", "10", "USD"]]
    sheet = one_sheet("c.csv", csv_bytes(rows))
    rep = parse_sheet(sheet, template("google_ads_campaign"))
    assert not rep.records and "conversion rate" in rep.row_errors[0]["reason"]
    rep = parse_sheet(sheet, template("google_ads_campaign"), fx_rates={"USD": 84.0})
    assert rep.records[0]["spend"] == 840.0 and rep.records[0]["currency"] == "INR"


def test_range_report_period_from_filename_or_manual():
    data = samples.amazon_business_report_csv()
    rep = parse_sheet(one_sheet("BusinessReport-01-10-2026-31-10-2026.csv", data), template("amazon_seller_business_report_child_asin"))
    assert rep.records and all(r["period_start"] == date(2026, 10, 1) and r["period_end"] == date(2026, 10, 31) and not r["is_daily"]
                               for r in rep.records)
    sheet = one_sheet("BusinessReport.csv", data)
    rep = parse_sheet(sheet, template("amazon_seller_business_report_child_asin"))
    assert not rep.records and "period" in rep.report_issues[0].lower()
    rep = parse_sheet(sheet, template("amazon_seller_business_report_child_asin"), period_override=(date(2026, 9, 1), date(2026, 9, 30)))
    assert rep.records[0]["period_start"] == date(2026, 9, 1)
    assert rep.records[0]["gross_sales"] > 0  # "₹12,345.00" parsed


def test_amazon_attribution_window_from_header():
    rep = parse_sheet(one_sheet("c.xlsx", samples.amazon_ads_campaign_xlsx(date(2026, 10, 1), date(2026, 10, 1))), template("amazon_ads_sp_campaign"))
    assert {r["attribution_window"] for r in rep.records} == {"7d"}


def test_amazon_settlement_amounts_classified():
    rep = parse_sheet(one_sheet("Settlement.txt", samples.amazon_settlement_txt(date(2026, 10, 1), date(2026, 10, 9))),
                      template("amazon_seller_settlement_flat_v2"))
    by_type = {}
    for r in rep.records:
        by_type.setdefault(r["transaction_type"], r)
    assert by_type["Order:Commission"]["marketplace_commission"] < 0
    assert by_type["Order:Principal"]["revenue"] > 0
    assert by_type["Order:FBAPerUnitFulfillmentFee"]["fulfilment_charges"] == -45
    assert rep.skipped_rows == 1  # settlement summary line
