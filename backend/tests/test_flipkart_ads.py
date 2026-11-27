"""Flipkart Ads campaign report (layout from an original export; values synthetic)."""
from .test_api import upload

PRE = "Start Time, 2026-10-01 00:00:00\nEnd Time, 2026-10-31 23:59:59\nAll Campaigns of:\nAdvertiser: example(abc)\n"
HDR = ("Campaign ID,Campaign Name,Campaign Status,Budgeting Type,campaign_start_date,campaign_end_date,Campaign Type,Campaign Budget,"
       "campaign_createdAt,Average CPC,Ad Spend,Views,Clicks,Total converted units,Total Revenue (Rs.),ROI\n")
ROWS = ("C1,Cookie_PLA,LIVE,DAILY_BUDGET,2026-08-21T08:59:57.000+05:30,,CPC,600.0,2026-08-21T09:02:07.000+05:30,8.5,1000.00,50000,200,10,3000.0000,3.0\n"
        "C2,Bars_PLA,LIVE,DAILY_BUDGET,2026-07-13T17:59:45.000+05:30,2027-02-20T17:05:40.000+05:30,CPC,300.0,2026-07-13T17:59:45.000+05:30,2,500.00,10000,100,2,250.0000,0.5\n")
DATA = (PRE + HDR + ROWS).encode()


def test_report_period_from_header_lines_not_campaign_dates(client):
    imp = upload(client, "Flipkart_Ads_Oct_2026.csv", DATA)["imports"][0]
    assert imp["report_type"] == "flipkart_ads_campaign" and imp["status"] == "ready"
    p = client.get(f"/api/imports/{imp['id']}").json()["preview"]
    assert p["date_range"] == ["2026-10-01", "2026-10-31"] and "period_start" not in p["mapped_columns"]
    client.post(f"/api/imports/{imp['id']}/commit", json={})
    fk = next(x for x in client.get("/api/ad-spend?from_month=2026-07&to_month=2026-10").json()["platforms"] if x["key"] == "flipkart_ads")
    rows = {r["month"][:7]: r for r in fk["rows"]}
    assert rows["2026-10"]["spend"] == 1500 and rows["2026-10"]["orders"] == 12 and rows["2026-10"]["revenue"] == 3250
    assert rows["2026-07"]["spend"] is None and rows["2026-08"]["spend"] is None


def test_reprocess_moves_rows_imported_with_old_template_to_correct_month(client, db):
    from app.models import AdPerformance, ReportTemplate
    t = db.query(ReportTemplate).filter_by(key="flipkart_ads_campaign").one()
    good = dict(t.definition)
    bad = {**good, "columns": {**good["columns"], "period_start": {"aliases": ["re:start date"]}, "period_end": {"aliases": ["re:end date"]}}}
    t.definition = bad
    db.commit()
    imp = upload(client, "Flipkart_Sales_Oct_2026.csv", DATA, auto_commit=True)["imports"][0]  # the old, wrong reading
    assert {r.period_start.month for r in db.query(AdPerformance)} == {8, 7}
    t.definition = good
    db.commit()
    res = client.post("/api/imports/reprocess", json={}).json()["results"]
    assert res[0]["status"] == "committed"
    db.expire_all()
    rows = db.query(AdPerformance).all()
    assert len(rows) == 2 and {(r.period_start.month, r.period_end.day) for r in rows} == {(10, 31)}
    assert client.post(f"/api/imports/{imp['id']}/rollback").status_code == 200
    db.expire_all()
    assert db.query(AdPerformance).count() == 0


def test_reprocess_cleans_misdated_rows_shared_by_several_monthly_files(client, db):
    """Old template put each campaign on its start date, so the same campaign in the July and
    October files collided on one wrong key. Re-processing must leave exactly July + October."""
    from app.models import ReportTemplate
    t = db.query(ReportTemplate).filter_by(key="flipkart_ads_campaign").one()
    good = dict(t.definition)
    t.definition = {**good, "columns": {**good["columns"], "period_start": {"aliases": ["re:start date"]}, "period_end": {"aliases": ["re:end date"]}}}
    db.commit()
    jul = DATA.replace(b"2026-10-01 00:00:00", b"2026-07-01 00:00:00").replace(b"2026-10-31 23:59:59", b"2026-07-31 23:59:59") \
              .replace(b"1000.00,50000", b"700.00,50000")
    upload(client, "Flipkart_Sales_July_2026.csv", jul, auto_commit=True)
    upload(client, "Flipkart_Sales_Oct_2026.csv", DATA, auto_commit=True)
    t.definition = good
    db.commit()
    assert all(r["status"] == "committed" for r in client.post("/api/imports/reprocess", json={}).json()["results"])
    fk = next(x for x in client.get("/api/ad-spend?from_month=2026-06&to_month=2026-10").json()["platforms"] if x["key"] == "flipkart_ads")
    assert {r["month"][:7]: r["spend"] for r in fk["rows"] if r["spend"]} == {"2026-07": 1200, "2026-10": 1500}
