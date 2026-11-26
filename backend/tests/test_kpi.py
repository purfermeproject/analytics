"""KPI formulas, period logic, granularity selection and attribution separation."""
from datetime import date

import pytest

from app import samples
from app.kpi import analytics as A
from app.kpi import periods
from app.kpi.data import Filters
from app.kpi.metrics import ad_metrics, blended_metrics, pct_change, safe_div, sales_metrics
from app.models import CampaignChannelRule, PerformanceTarget

from .helpers import csv_bytes, upload
from .test_pipeline import commit_all, google_csv


def test_formulas():
    m = ad_metrics({"spend": 500.0, "impressions": 100000.0, "clicks": 1000.0, "attributed_orders": 25.0, "attributed_revenue": 2000.0})
    assert m["ctr"] == 1.0 and m["cpc"] == 0.5 and m["cpm"] == 5.0 and m["cvr"] == 2.5 and m["cpo"] == 20.0
    assert m["roas"] == 4.0 and m["acos"] == 25.0
    s = sales_metrics({"net_sales": 10000.0, "gross_sales": 12000.0, "orders": 40.0, "units_sold": 50.0, "returned_units": 5.0})
    assert s["aov"] == 250.0 and s["asp"] == 200.0 and s["return_rate"] == 10.0
    b = blended_metrics(10000.0, 2500.0)
    assert b["tacos"] == 25.0 and b["mer"] == 4.0


def test_division_by_zero_and_missing_are_unavailable():
    assert safe_div(10, 0) is None and safe_div(None, 5) is None and safe_div(5, None) is None
    m = ad_metrics({"spend": 100.0, "impressions": 0.0, "clicks": 0.0, "attributed_orders": None, "attributed_revenue": None})
    assert m["ctr"] is None and m["cpc"] is None and m["roas"] is None and m["cvr"] is None
    assert pct_change(10, 0) is None and pct_change(None, 3) is None and pct_change(15, 10) == 50


def test_ratios_from_aggregates_not_average_of_daily(db):
    # Day 1: spend 100, revenue 1000 (ROAS 10). Day 2: spend 900, revenue 900 (ROAS 1). Average of ROAS = 5.5; correct = 1.9
    rows = [["Brand", "1", "2026-11-01", "1000", "10", "100", "1", "1000"], ["Brand", "1", "2026-11-02", "9000", "900", "900", "1", "900"]]
    commit_all(db, upload(db, "g.csv", google_csv(rows)))
    s = A.summary(A.Ctx.load(db), Filters(date(2026, 11, 1), date(2026, 11, 2)))
    assert s["roas"] == pytest.approx(1.9) and s["ctr"] == pytest.approx(910 / 10000 * 100)
    ts = A.timeseries(A.Ctx.load(db), Filters(date(2026, 11, 1), date(2026, 11, 30)), "month")
    assert ts["series"][0]["roas"] == pytest.approx(1.9)


def test_reporting_levels_never_summed(db):
    commit_all(db, upload(db, "SAMPLE_Amazon_October_2026.zip", samples.amazon_zip()))
    ctx = A.Ctx.load(db)
    f = Filters(date(2026, 10, 1), date(2026, 10, 31))
    s = A.summary(ctx, f)
    from sqlalchemy import func, select

    from app.models import AdPerformance
    campaign_spend = db.scalar(select(func.sum(AdPerformance.spend)).where(AdPerformance.granularity == "campaign"))
    all_spend = db.scalar(select(func.sum(AdPerformance.spend)))
    assert all_spend > campaign_spend
    assert s["spend"] == pytest.approx(campaign_spend)


def test_attributed_revenue_never_added_to_sales(db):
    commit_all(db, upload(db, "SAMPLE_Shopify_October_2026.zip", samples.shopify_zip()))
    ctx = A.Ctx.load(db)
    f = Filters(date(2026, 10, 1), date(2026, 10, 31))
    before = A.summary(ctx, f)
    commit_all(db, upload(db, "SAMPLE_Meta_Ads_October_2026.zip", samples.meta_zip()))
    after = A.summary(ctx, f)
    assert after["revenue"] == before["revenue"]
    assert after["attributed_revenue"] > 0 and after["mer"] == pytest.approx(after["revenue"] / after["spend"])


def test_meta_spend_unassigned_until_rule(db):
    commit_all(db, upload(db, "SAMPLE_Shopify_October_2026.zip", samples.shopify_zip()))
    commit_all(db, upload(db, "SAMPLE_Meta_Ads_October_2026.zip", samples.meta_zip()))
    ctx = A.Ctx.load(db)
    f = Filters(date(2026, 10, 1), date(2026, 10, 31))
    ch = {r["channel"]: r for r in A.channel_breakdown(ctx, f)}
    assert ch["shopify"]["spend"] is None and ch["unassigned"]["spend"] > 0
    db.add(CampaignChannelRule(ad_platform="meta_ads", match_type="name_contains", pattern="shopify", sales_channel="shopify"))
    db.add(CampaignChannelRule(ad_platform="meta_ads", match_type="name_contains", pattern="amazon", sales_channel="amazon"))
    db.commit()
    ch = {r["channel"]: r for r in A.channel_breakdown(ctx, f)}
    assert ch["shopify"]["spend"] > 0 and ch["amazon"]["spend"] > 0 and "unassigned" not in ch
    assert ch["shopify"]["tacos"] == pytest.approx(ch["shopify"]["spend"] / ch["shopify"]["revenue"] * 100)


def test_missing_data_is_none_not_zero(db):
    ctx = A.Ctx.load(db)
    s = A.summary(ctx, Filters(date(2026, 1, 1), date(2026, 1, 31)))
    assert s["revenue"] is None and s["spend"] is None and s["mer"] is None
    ts = A.timeseries(ctx, Filters(date(2026, 1, 1), date(2026, 1, 3)), "day")
    assert [r["revenue"] for r in ts["series"]] == [None, None, None]


def test_filters_platform_and_product(db):
    for name, fn in (("a.zip", samples.amazon_zip), ("s.zip", samples.shopify_zip), ("Flipkart_Oct.zip", samples.flipkart_zip)):
        commit_all(db, upload(db, name, fn()))
    ctx = A.Ctx.load(db)
    f = Filters(date(2026, 10, 1), date(2026, 10, 31))
    total = A.summary(ctx, f)["revenue"]
    shop = A.summary(ctx, Filters(f.start, f.end, channels=["shopify"]))["revenue"]
    fk = A.summary(ctx, Filters(f.start, f.end, channels=["flipkart"]))["revenue"]
    assert 0 < shop < total and 0 < fk < total
    from sqlalchemy import select

    from app.ingestion.pipeline import relink_products
    from app.models import Product, ProductIdentifier
    p = Product(internal_sku="PF-CK-CHOC-150", name="Cookies", category="Cookies", cogs=62)
    db.add(p)
    db.flush()
    db.add(ProductIdentifier(product_id=p.id, id_type="shopify_sku", value="PF-CK-CHOC-150"))
    db.commit()
    relink_products(db)
    only = A.summary(ctx, Filters(f.start, f.end, product_ids=[p.id]))
    assert 0 < only["revenue"] < shop
    cat = A.summary(ctx, Filters(f.start, f.end, categories=["Cookies"]))
    assert cat["revenue"] == only["revenue"]
    _ = select


def test_campaign_indicators_only_with_configured_targets(db):
    rows = [["Brand", "1", "2026-11-01", "10000", "500", "1000", "0", "0"], ["Brand", "1", "2026-10-31", "10000", "100", "100", "5", "2000"]]
    commit_all(db, upload(db, "g.csv", google_csv(rows)))
    ctx = A.Ctx.load(db)
    f = Filters(date(2026, 11, 1), date(2026, 11, 1))
    r = A.campaigns(ctx, f)
    assert r["rows"][0]["indicators"] == [] and r["notes"]
    t = db.query(PerformanceTarget).filter_by(ad_platform="google_ads").one()
    t.min_cvr, t.cpc_increase_pct, t.min_spend_for_evaluation = 1.0, 20.0, 500.0
    db.commit()
    codes = {i["code"] for i in A.campaigns(ctx, f)["rows"][0]["indicators"]}
    assert codes == {"high_spend_low_conversions", "increasing_cpc"}


@pytest.mark.parametrize("preset,today,expected", [
    ("month_to_date", date(2026, 11, 26), (date(2026, 11, 1), date(2026, 11, 26))),
    ("fiscal_year_to_date", date(2026, 11, 26), (date(2026, 4, 1), date(2026, 11, 26))),
    ("fiscal_year_to_date", date(2027, 2, 10), (date(2026, 4, 1), date(2027, 2, 10))),
    ("last_fiscal_year", date(2026, 11, 26), (date(2025, 4, 1), date(2026, 3, 31))),
    ("quarter_to_date", date(2026, 11, 26), (date(2026, 10, 1), date(2026, 11, 26))),
    ("last_quarter", date(2026, 11, 26), (date(2026, 7, 1), date(2026, 9, 30))),
    ("last_month", date(2026, 3, 15), (date(2026, 2, 1), date(2026, 2, 28))),
    ("last_7_days", date(2026, 11, 26), (date(2026, 11, 20), date(2026, 11, 26))),
    ("yesterday", date(2026, 11, 26), (date(2026, 11, 25), date(2026, 11, 25))),
    ("year_to_date", date(2026, 11, 26), (date(2026, 1, 1), date(2026, 11, 26))),
])
def test_period_presets(preset, today, expected):
    assert periods.resolve_period(preset, today=today) == expected


def test_comparison_periods_and_labels():
    assert periods.comparison_period(date(2026, 10, 1), date(2026, 10, 31)) == (date(2026, 9, 1), date(2026, 9, 30))
    assert periods.comparison_period(date(2026, 11, 1), date(2026, 11, 26)) == (date(2026, 10, 6), date(2026, 10, 31))
    assert periods.comparison_period(date(2026, 11, 1), date(2026, 11, 26), "previous_month") == (date(2026, 10, 1), date(2026, 10, 26))
    assert periods.comparison_period(date(2026, 11, 20), date(2026, 11, 26)) == (date(2026, 11, 13), date(2026, 11, 19))
    assert periods.comparison_period(date(2026, 10, 1), date(2026, 10, 31), "previous_year") == (date(2025, 10, 1), date(2025, 10, 31))
    assert periods.bucket_label(date(2026, 10, 1), "quarter") == "FY27 Q3"
    assert periods.bucket_label(date(2026, 4, 1), "year") == "FY2026-27"
    assert periods.bucket_label(date(2026, 1, 1), "year", fiscal=False) == "2026"


def test_profitability_is_provisional_without_costs(db):
    commit_all(db, upload(db, "s.zip", samples.shopify_zip()))
    p = A.profitability(A.Ctx.load(db), Filters(date(2026, 10, 1), date(2026, 10, 31)))
    assert p["provisional"] and p["totals"]["gross_profit"] is None
    assert any("COGS" in r for r in p["rows"][0]["provisional_reasons"])


def test_profitability_with_cogs_and_gst(db):
    from app.ingestion.pipeline import relink_products
    from app.models import Product, ProductIdentifier
    rows = [["Name", "Created at", "Lineitem quantity", "Lineitem price", "Lineitem sku", "Taxes", "Currency"],
            ["#1", "2026-10-01 10:00:00 +0530", "2", "118", "SKU1", "36", "INR"]]
    commit_all(db, upload(db, "Shopify_orders.csv", csv_bytes(rows)))
    p = Product(internal_sku="SKU1", name="Cookies", cogs=30, gst_rate=18)
    db.add(p)
    db.flush()
    db.add(ProductIdentifier(product_id=p.id, id_type="shopify_sku", value="SKU1"))
    db.commit()
    relink_products(db)
    res = A.profitability(A.Ctx.load(db), Filters(date(2026, 10, 1), date(2026, 10, 31)))
    r = res["rows"][0]
    assert r["revenue"] == 236 and r["revenue_ex_gst"] == 200 and r["cogs"] == 60 and r["gross_profit"] == 140
    assert r["gross_margin_pct"] == pytest.approx(70.0) and not r["provisional"]
    assert r["break_even_roas"] == pytest.approx(200 / 140)


def test_inventory_cover_and_reorder(db):
    commit_all(db, upload(db, "SAMPLE_Instamart_October_2026.zip", samples.instamart_zip()))
    inv = A.inventory(A.Ctx.load(db), Filters(date(2026, 10, 1), date(2026, 10, 31)))
    r = inv["rows"][0]
    assert r["avg_daily_sales"] == pytest.approx(r["units_sold_window"] / 30)
    assert r["days_of_cover"] == pytest.approx(r["available_qty"] / r["avg_daily_sales"])
    expected = max(0, r["avg_daily_sales"] * 22 - r["available_qty"])
    assert r["reorder_qty"] == pytest.approx(expected)


def test_daily_summaries_and_rollups(db):
    commit_all(db, upload(db, "s.zip", samples.shopify_zip()))
    ctx = A.Ctx.load(db)
    f = Filters(date(2026, 10, 1), date(2026, 10, 31))
    daily = A.timeseries(ctx, f, "day")["series"]
    weekly = A.timeseries(ctx, f, "week")["series"]
    monthly = A.timeseries(ctx, f, "month")["series"]
    yearly = A.timeseries(ctx, f, "year")["series"]
    total = sum(r["revenue"] or 0 for r in daily)
    assert len(daily) == 31 and monthly[0]["revenue"] == pytest.approx(total)
    assert sum(r["revenue"] or 0 for r in weekly) == pytest.approx(total) and yearly[0]["revenue"] == pytest.approx(total)
