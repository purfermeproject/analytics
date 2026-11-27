"""Simple ad spend & recharge dashboard."""
from datetime import date

from .test_pipeline import google_csv


def test_dashboard_spend_gst_recharge_balance(client):
    rows = [["Brand", "1", f"2026-10-{d:02d}", "1000", "10", "100", "1", "300"] for d in range(1, 11)]
    client.post("/api/uploads", files=[("files", ("Google_oct.csv", google_csv(rows), "text/csv"))], data={"auto_commit": "true"})
    assert client.post("/api/recharges", json={"recharge_date": "2026-10-02", "ad_platform": "google_ads", "amount": 2000}).status_code == 200
    assert client.post("/api/recharges", json={"recharge_date": "2026-11-05", "ad_platform": "meta_ads", "amount": 500}).status_code == 200
    assert client.post("/api/recharges", json={"recharge_date": "2026-11-05", "ad_platform": "meta_ads", "amount": -5}).status_code == 422
    client.put("/api/ad-wallets/google_ads", json={"gst_rate": 18, "opening_balance": 100})
    d = client.get("/api/ad-spend?from_month=2026-10&to_month=2026-11").json()
    g = next(p for p in d["platforms"] if p["key"] == "google_ads")
    oct_ = g["rows"][0]
    assert oct_["spend"] == 1000 and oct_["gst"] == 180 and oct_["spend_incl_gst"] == 1180 and oct_["recharged"] == 2000
    assert oct_["orders"] == 10 and oct_["roas"] == 3.0
    assert oct_["wallet_balance"] == 100 + 2000 - 1180 and g["wallet_balance"] == 920
    meta = next(p for p in d["platforms"] if p["key"] == "meta_ads")
    assert meta["wallet_balance"] == 500 and meta["rows"][1]["recharged"] == 500 and meta["rows"][1]["spend"] is None
    assert [p["key"] for p in d["platforms"]][:4] == ["amazon_ads", "flipkart_ads", "instamart_ads", "meta_ads"]
    assert d["totals"]["recharged"] == 2500 and d["totals"]["spend"] == 1000
    assert d["months"][0]["month"] == "2026-10-01" and d["months"][0]["spend"] == 1000
    # recharges flow into the Excel tracker
    import io

    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(client.get("/api/exports/ad-spend-tracker").content))
    log = [r for r in wb["Recharge Log"].iter_rows(min_row=2, max_col=3, values_only=True) if r[0]]
    assert len(log) == 2 and log[0][1] == "Google Ads" and log[0][2] == 2000
    rid = client.get("/api/recharges").json()["items"][0]["id"]
    assert client.delete(f"/api/recharges/{rid}").json()["deleted"]
    _ = date


def test_reprocess_fills_values_from_improved_rules(client, db):
    """An import made before a mapping fix (orders/revenue missing) is corrected by re-processing."""
    from sqlalchemy import update

    from app.models import AdPerformance

    from .test_meta_export_format import HEADER, row
    from .helpers import csv_bytes
    data = csv_bytes([HEADER, row("Sales A", "10", "actions:offsite_conversion.fb_pixel_purchase", "1000", "5000", "100", "2.5")])
    r = client.post("/api/uploads", files=[("files", ("Purferme-Project-Campaigns-1-Oct-2026-31-Oct-2026.csv", data, "text/csv"))],
                    data={"auto_commit": "true"}).json()
    imp_id = r["uploads"][0]["imports"][0]["id"]
    db.execute(update(AdPerformance).values(attributed_orders=None, attributed_revenue=None))  # simulate the old import
    db.commit()
    meta = lambda: next(p for p in client.get("/api/ad-spend?from_month=2026-10&to_month=2026-10").json()["platforms"] if p["key"] == "meta_ads")
    before = meta()
    assert before["totals"]["spend"] == 1000 and before["totals"]["orders"] is None and before["totals"]["roas"] is None  # shown as "—", not 0
    res = client.post("/api/imports/reprocess", json={}).json()["results"]
    assert res[0]["status"] == "committed" and res[0]["updated"] == 1
    after = meta()
    assert after["totals"]["orders"] == 10 and after["totals"]["revenue"] == 2500 and after["totals"]["roas"] == 2.5
    assert client.post(f"/api/imports/{imp_id}/rollback").status_code == 200  # rollback still works after re-processing


def test_all_data_backup_excel(client):
    import io
    from openpyxl import load_workbook
    r = client.post("/api/recharges", json={"recharge_date": "2026-08-05", "ad_platform": "instamart_ads", "amount": 40000})
    assert r.status_code == 200
    client.put("/api/ad-wallets/instamart_ads", json={"opening_balance": 500, "gst_rate": 0.18})
    r = client.get("/api/exports/all-data")
    assert r.status_code == 200
    wb = load_workbook(io.BytesIO(r.content))
    assert {"About", "Recharges", "Ad data", "Wallet settings", "Import history"} <= set(wb.sheetnames)
    rc = list(wb["Recharges"].values)
    assert any(40000 in row for row in rc[1:])
    assert "instamart_ads" in [row[0] for row in wb["Wallet settings"].values]
