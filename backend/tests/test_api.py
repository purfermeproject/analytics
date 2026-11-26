"""End-to-end API tests: upload → preview → commit → dashboards → exports, plus RBAC."""
import io
import time
import uuid

import jwt
import pytest
from openpyxl import load_workbook

from app import samples
from app.config import get_settings


def upload(client, name, data, **form):
    r = client.post("/api/uploads", files=[("files", (name, data, "application/zip"))], data={k: str(v).lower() for k, v in form.items()})
    assert r.status_code == 200, r.text
    return r.json()["uploads"][0]


def test_full_flow(client):
    up = upload(client, "SAMPLE_Amazon_October_2026.zip", samples.amazon_zip())
    assert len(up["imports"]) == 6 and all(i["status"] == "ready" for i in up["imports"])
    detail = client.get(f"/api/imports/{up['imports'][0]['id']}").json()
    p = detail["preview"]
    for key in ("platform", "template_name", "date_range", "detected_columns", "mapped_columns", "unmapped_columns", "total_rows",
                "duplicate_rows_in_file", "missing_products", "error_count"):
        assert key in p
    res = client.post("/api/imports/commit-batch", json={"ids": [i["id"] for i in up["imports"]]}).json()
    assert all(r["status"] == "committed" for r in res["results"])
    upload(client, "SAMPLE_Shopify_October_2026.zip", samples.shopify_zip(), auto_commit=True)
    q = "period=custom&start=2026-10-01&end=2026-10-31"
    ov = client.get(f"/api/analytics/overview?{q}").json()
    assert ov["kpis"]["revenue"]["value"] > 0 and ov["kpis"]["spend"]["value"] > 0 and ov["kpis"]["mer"]["value"] > 0
    assert {c["channel"] for c in ov["channels"]} >= {"amazon", "shopify"}
    assert len(ov["timeseries"]["series"]) == 31 and ov["freshness"]
    for path in ("sales", "advertising", "platforms", "platforms/amazon", "platforms/meta_ads", "products", "campaigns",
                 "campaigns?level=search_term", "profitability", "profitability?by=product", "inventory", "growth", "freshness", "filters"):
        sep = "&" if "?" in path else "?"
        r = client.get(f"/api/analytics/{path}{sep}{q}")
        assert r.status_code == 200, (path, r.text)
    shop = client.get(f"/api/analytics/overview?{q}&channels=shopify").json()
    assert shop["kpis"]["revenue"]["value"] < ov["kpis"]["revenue"]["value"]
    hist = client.get("/api/imports").json()
    assert hist["total"] >= 8


def test_exports(client):
    upload(client, "SAMPLE_Shopify_October_2026.zip", samples.shopify_zip(), auto_commit=True)
    q = "period=custom&start=2026-10-01&end=2026-10-31"
    for report in ("platform", "monthly", "product", "campaign", "advertising", "profitability", "inventory"):
        x = client.get(f"/api/exports/{report}?format=xlsx&{q}")
        assert x.status_code == 200 and x.content[:2] == b"PK", report
        load_workbook(io.BytesIO(x.content))
        c = client.get(f"/api/exports/{report}?format=csv&{q}")
        assert c.status_code == 200 and c.text.lstrip("﻿").split("\n")[0]
        pdf = client.get(f"/api/exports/{report}?format=pdf&{q}")
        assert pdf.content[:4] == b"%PDF"
    m = client.get("/api/exports/monthly-consolidated?month=2026-10")
    wb = load_workbook(io.BytesIO(m.content))
    assert "Executive Summary" in wb.sheetnames and "Profitability" in wb.sheetnames
    assert client.get("/api/exports/monthly-consolidated?month=2026-10&format=pdf").content[:4] == b"%PDF"


def test_formula_injection_escaped():
    from app.exports.builders import safe_cell, to_csv
    assert safe_cell("=HYPERLINK(\"x\")") == "'=HYPERLINK(\"x\")" and safe_cell("-12.5") == "-12.5" and safe_cell("@x") == "'@x"
    assert b"'=1+1" in to_csv(["a"], [["=1+1"]])


def test_errors_csv_and_reject(client):
    data = b"Campaign,Day,Cost\nA,2026-10-01,10\nB,bad,5\n"
    up = upload(client, "Google_campaign.csv", data)
    imp = up["imports"][0]
    csv_text = client.get(f"/api/imports/{imp['id']}/errors.csv").text
    assert "bad" in csv_text and "Google_campaign.csv" in csv_text and ",3," in csv_text
    assert client.post(f"/api/imports/{imp['id']}/reject").json()["status"] == "rejected"
    assert client.post(f"/api/imports/{imp['id']}/commit", json={}).status_code == 400


def test_period_override_flow(client):
    up = upload(client, "BusinessReport.csv", samples.amazon_business_report_csv())
    imp = up["imports"][0]
    assert imp["status"] == "needs_period"
    r = client.post(f"/api/imports/{imp['id']}/period", json={"start": "2026-09-01", "end": "2026-09-30"}).json()
    assert r["status"] == "ready" and r["preview"]["date_range"] == ["2026-09-01", "2026-09-30"]


def test_product_master_csv_import(client):
    r = client.post("/api/products/import", files=[("file", ("p.csv", samples.product_master_csv(), "text/csv"))]).json()
    assert r["created"] == 5 and not r["errors"]
    items = client.get("/api/products").json()["items"]
    assert len(items) == 5 and any(i["id_type"] == "amazon_asin" for i in items[0]["identifiers"])
    upload(client, "SAMPLE_Instamart_October_2026.zip", samples.instamart_zip(), auto_commit=True)
    assert client.get("/api/products/unmapped").json()["items"] == []
    prods = client.get("/api/analytics/products?period=custom&start=2026-10-01&end=2026-10-31").json()["products"]
    assert all(p["mapped"] for p in prods) and prods[0]["category"]


def test_settings_and_rules(client):
    s = client.get("/api/settings").json()
    assert s["reporting"]["fiscal_year_start_month"] == 4
    r = client.post("/api/channel-rules", json={"ad_platform": "meta_ads", "match_type": "name_contains", "pattern": "shopify", "sales_channel": "shopify"})
    assert r.status_code == 200
    assert client.post("/api/channel-rules", json={"ad_platform": "meta_ads", "match_type": "name_regex", "pattern": "(", "sales_channel": "shopify"}).status_code == 400
    t = client.put("/api/performance-targets/meta_ads", json={"target_roas": 3, "min_ctr": ""}).json()
    assert t["target_roas"] == 3 and t["min_ctr"] is None
    assert client.put("/api/settings/fx_rates", json={"USD": 84}).json() == {"USD": 84}


# --------------------------------------------------------------------------- RBAC with Supabase-style JWTs
@pytest.fixture()
def supa(monkeypatch, client):
    s = get_settings()
    monkeypatch.setattr(s, "auth_mode", "supabase")
    monkeypatch.setattr(s, "supabase_jwt_secret", "test-secret-of-sufficient-length-0123456789")
    monkeypatch.setattr(s, "admin_emails", "boss@purferme.example")

    def token(email):
        return jwt.encode({"sub": str(uuid.uuid5(uuid.NAMESPACE_DNS, email)), "email": email, "aud": "authenticated",
                           "exp": int(time.time()) + 600}, "test-secret-of-sufficient-length-0123456789", algorithm="HS256")
    return token


def h(t):
    return {"Authorization": f"Bearer {t}"}


def test_rbac(client, supa):
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers=h("garbage")).status_code == 401
    admin = supa("boss@purferme.example")
    assert client.get("/api/me", headers=h(admin)).json()["role"] == "admin"
    mgmt = supa("viewer@purferme.example")
    me = client.get("/api/me", headers=h(mgmt)).json()
    assert me["role"] == "management"
    assert client.get("/api/analytics/overview", headers=h(mgmt)).status_code == 200
    assert client.post("/api/uploads", headers=h(mgmt), files=[("files", ("a.csv", b"a,b\n1,2\n", "text/csv"))]).status_code == 403
    assert client.put("/api/settings/fx_rates", headers=h(mgmt), json={}).status_code == 403
    users = client.get("/api/users", headers=h(admin)).json()["items"]
    mid = next(u["id"] for u in users if u["email"] == "viewer@purferme.example")
    assert client.put(f"/api/users/{mid}", headers=h(admin), json={"role": "marketing"}).status_code == 200
    assert client.get("/api/analytics/advertising", headers=h(mgmt)).status_code == 200
    assert client.get("/api/analytics/inventory", headers=h(mgmt)).status_code == 403  # marketing has no inventory access
    assert client.post("/api/uploads", headers=h(mgmt), files=[("files", ("a.csv", b"a,b\n1,2\n", "text/csv"))]).status_code == 200
    client.put(f"/api/users/{mid}", headers=h(admin), json={"is_active": False})
    assert client.get("/api/me", headers=h(mgmt)).status_code == 403
    logs = client.get("/api/audit-logs", headers=h(admin)).json()["items"]
    assert any(l["action"] == "user_update" for l in logs)
