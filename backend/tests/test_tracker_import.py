"""Importing an Ad Spend Tracker workbook into the database."""
from datetime import date

from app.exports.tracker import build_tracker


def _tracker(manual_rows, recharges, opening=None):
    existing = {"start_month": date(2026, 7, 1), "gst": {"Meta Ads": 0.18}, "opening": opening or {},
                "recharges": recharges, "manual_rows": manual_rows}
    data, _ = build_tracker([], existing)
    return data


def _post(client, data):
    r = client.post("/api/ad-spend/import-tracker", files={"file": ("tracker.xlsx", data, "application/octet-stream")})
    assert r.status_code == 200, r.text
    return r.json()


def test_tracker_import_adds_recharges_wallets_and_months_once(client):
    data = _tracker(
        [["Meta Ads", date(2026, 7, 1), date(2026, 7, 31), "Camp A", 1000.0, 5000, 100, 4, 1600.0, None, "typed"],
         ["Meta Ads", date(2026, 7, 1), date(2026, 7, 31), "Camp B", 500.0, 2000, 40, 1, 300.0, None, "typed"],
         ["Instamart Ads", date(2026, 8, 1), date(2026, 8, 31), "IM", 200.0, None, None, None, None, None, "typed"]],
        [[date(2026, 7, 7), "Meta Ads", 25000, "UPI", "T1", None], [date(2026, 8, 5), "Instamart Ads", 5900, None, None, "note"]],
        opening={"Meta Ads": 1000})
    j = _post(client, data)
    assert j["recharges_added"] == 2 and j["ad_rows_added"] == 3 and "meta_ads" in j["wallets_updated"]
    d = client.get("/api/ad-spend?from_month=2026-07&to_month=2026-08").json()
    meta = [p for p in d["platforms"] if p["key"] == "meta_ads"][0]
    assert meta["totals"]["spend"] == 1500 and meta["totals"]["orders"] == 5 and meta["opening_balance"] == 1000
    assert round(meta["wallet_balance"], 2) == round(1000 + 25000 - 1500 * 1.18, 2)
    again = _post(client, data)  # nothing twice
    assert again["recharges_added"] == 0 and again["ad_rows_added"] == 0 and len(again["months_already_in_app"]) == 2
    # rollback removes the ad rows but keeps recharges
    assert client.post(f"/api/imports/{j['import_id']}/rollback", json={}).status_code == 200
    d = client.get("/api/ad-spend?from_month=2026-07&to_month=2026-08").json()
    meta = [p for p in d["platforms"] if p["key"] == "meta_ads"][0]
    assert not meta["totals"]["spend"] and meta["totals"]["recharged"] == 25000


def test_months_from_original_reports_are_not_overwritten(client):
    csv = ("Reporting starts,Reporting ends,Campaign name,Amount spent (INR),Impressions,Link clicks,Results,Result indicator\n"
           "2026-07-01,2026-07-31,Real campaign,999.5,100,10,2,actions:offsite_conversion.fb_pixel_purchase\n").encode()
    up = client.post("/api/uploads", files=[("files", ("Meta_Ads_Jul_2026.csv", csv, "text/csv"))], data={"auto_commit": "true"}).json()
    assert up["uploads"][0]["imports"][0]["status"] == "committed", up
    data = _tracker([["Meta Ads", date(2026, 7, 1), date(2026, 7, 31), "Typed", 5000.0, None, None, None, None, None, "typed"]], [])
    j = _post(client, data)
    assert j["ad_rows_added"] == 0 and j["months_already_in_app"] == ["meta_ads Jul 2026"]
    d = client.get("/api/ad-spend?from_month=2026-07&to_month=2026-07").json()
    assert [p for p in d["platforms"] if p["key"] == "meta_ads"][0]["totals"]["spend"] == 999.5


def test_not_a_tracker(client):
    import io

    from openpyxl import Workbook
    buf = io.BytesIO()
    Workbook().save(buf)
    r = client.post("/api/ad-spend/import-tracker", files={"file": ("x.xlsx", buf.getvalue(), "application/octet-stream")})
    assert r.status_code == 400 and "Ad Spend Tracker" in r.json()["detail"]
