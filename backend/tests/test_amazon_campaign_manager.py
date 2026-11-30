"""Amazon Ads Campaign Manager export (header layout from an original export; values are synthetic)."""
import csv
import io
from pathlib import Path

from .test_api import upload

HEADER = next(csv.reader(open(Path(__file__).parent / "fixtures" / "amazon_campaign_manager_header.csv", encoding="utf-8")))


def row(name, cid, typ, clicks, ctr, cost, purchases, sales):
    r = {h: "" for h in HEADER}
    r.update({"State": "ENABLED", "Campaign name": name, "Campaign ID": cid, "Country": "India", "Status": "Delivering", "Type": typ,
              "Targeting": "MANUAL", "Impressions": "0", "Clicks": clicks, "CTR": ctr, "Total cost": cost, "Total cost (converted)": cost,
              "Purchases": purchases, "Sales": sales, "Sales (converted)": sales, "Campaign bid strategy": "Dynamic bidding (down only)"})
    return [r[h] for h in HEADER]


def make(rows):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(HEADER)
    w.writerows(rows)
    return buf.getvalue().encode()


DATA = make([row("SP Cookies", "A1", "SP", "50", "0.0050", "₹1,000.00", "5", "₹2,500.00"),
             row("SD Remarketing", "A2", "SD", "10", "0.0020", "₹200.00", "0", "₹0.00"),
             row("Paused", "A3", "SB2", "0", "0", "₹0.00", "0", "₹0.00")])


def test_month_from_file_name(client):
    up = upload(client, "Amazon_Ads_Oct_2026.csv", DATA)
    imp = up["imports"][0]
    assert imp["report_type"] == "amazon_ads_campaign_manager_export" and imp["status"] == "ready"
    d = client.get(f"/api/imports/{imp['id']}").json()["preview"]
    assert d["date_range"] == ["2026-10-01", "2026-10-31"] and d["valid_records"] == 2 and d["skipped_rows"] == 1
    client.post(f"/api/imports/{imp['id']}/commit", json={})
    a = next(p for p in client.get("/api/ad-spend?from_month=2026-10&to_month=2026-10").json()["platforms"] if p["key"] == "amazon_ads")
    t = a["totals"]
    assert t["spend"] == 1200 and t["orders"] == 5 and t["revenue"] == 2500 and abs(t["roas"] - 2500 / 1200) < 1e-3
    assert t["impressions"] == 50 / 0.005 + 10 / 0.002  # estimated from clicks / CTR


def test_download_date_name_needs_month(client):
    up = upload(client, "Campaign_Nov_27_2026.csv", DATA)
    imp = up["imports"][0]
    assert imp["status"] == "needs_period"  # never guesses the month from the download date
    r = client.post(f"/api/imports/{imp['id']}/period", json={"start": "2026-09-01", "end": "2026-09-30"}).json()
    assert r["status"] == "ready" and r["preview"]["date_range"] == ["2026-09-01", "2026-09-30"]


def test_reprocess_recognises_files_uploaded_before_template_existed(client, db):
    from app.models import ReportTemplate
    t = db.query(ReportTemplate).filter_by(key="amazon_ads_campaign_manager_export").one()
    t.is_active = False  # simulate the older app version without this format
    db.commit()
    imp = upload(client, "Amazon_Ads_Sept_2026.csv", DATA)["imports"][0]
    assert imp["status"] == "needs_mapping"
    t.is_active = True
    db.commit()
    res = client.post("/api/imports/reprocess", json={}).json()["results"]
    r = next(x for x in res if x["id"] == imp["id"])
    assert r["status"] == "ready" and r["recognised_as"].startswith("Amazon Ads")
    assert client.get(f"/api/imports/{imp['id']}").json()["preview"]["date_range"] == ["2026-09-01", "2026-09-30"]


def test_month_with_no_activity_says_so(client):
    zero = make([row("SP Cookies", "A1", "SP", "0", "0", "₹0.00", "0", "₹0.00"),
                 row("SB Brand", "A2", "SB2", "0", "0", "₹0.00", "0", "₹0.00")])
    imp = upload(client, "Amazon_Ads_Nov_2025.csv", zero, auto_commit="true")["imports"][0]
    assert imp["status"] == "committed" and imp["inserted_records"] == 0
    assert "No activity" in imp["note"] and "Nov 2025" in imp["note"]
