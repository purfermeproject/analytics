"""Physical events and their charges."""


def _event(client, **kw):
    body = {"name": "Mumbai Food Fest", "start_date": "2026-10-10", "end_date": "2026-10-12", "city": "Mumbai",
            "event_type": "Pop-up stall", "status": "done", "sales_amount": 48000, "orders": 120} | kw
    r = client.post("/api/events", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def _charge(client, eid, **kw):
    body = {"expense_date": "2026-10-01", "category": "Stall / booth fee", "amount": 23600, "gst_amount": 3600,
            "payment_mode": "Bank transfer", "paid_by": "Company"} | kw
    r = client.post(f"/api/events/{eid}/expenses", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_event_costs_net_and_categories(client):
    e = _event(client)
    _charge(client, e["id"])
    _charge(client, e["id"], category="Travel", amount=6400, gst_amount=None, payment_mode="UPI", paid_by="Abhinav")
    x = _charge(client, e["id"], category="Samples / free product", amount=2000, gst_amount=None)
    d = client.get(f"/api/events/{e['id']}").json()
    assert d["cost"] == 32000 and d["gst"] == 3600 and d["net"] == 48000 - 32000 and d["paid_personally"] == 6400
    assert len(d["expenses"]) == 3
    # edit + delete a charge
    assert client.put(f"/api/event-expenses/{x['id']}", json={"category": "Samples / free product", "amount": 3000}).status_code == 200
    s = client.get("/api/events?from_month=2026-10&to_month=2026-10").json()
    assert s["totals"]["cost"] == 33000 and s["totals"]["sales"] == 48000 and s["totals"]["net"] == 15000 and s["totals"]["events"] == 1
    assert s["by_category"][0] == {"category": "Stall / booth fee", "amount": 23600.0}
    assert client.delete(f"/api/event-expenses/{x['id']}").json() == {"deleted": True}
    assert client.get(f"/api/events/{e['id']}").json()["cost"] == 30000
    # period filter by start date
    assert client.get("/api/events?from_month=2026-11&to_month=2026-12").json()["items"] == []


def test_event_without_sales_is_not_in_net_and_delete_removes_charges(client):
    a = _event(client)
    _charge(client, a["id"], amount=1000, gst_amount=None)
    b = _event(client, name="Pune sampling", start_date="2026-10-20", end_date=None, sales_amount=None, orders=None)
    _charge(client, b["id"], amount=5000, gst_amount=None)
    s = client.get("/api/events").json()
    assert s["totals"]["cost"] == 6000 and s["totals"]["net"] == 48000 - 1000
    assert client.delete(f"/api/events/{b['id']}").json() == {"deleted": True}
    assert client.get("/api/events").json()["totals"]["cost"] == 1000


def test_validation(client):
    r = client.post("/api/events", json={"name": "X", "start_date": "2026-10-10", "end_date": "2026-10-01"})
    assert r.status_code == 422
    e = _event(client)
    assert client.post(f"/api/events/{e['id']}/expenses", json={"category": "Travel", "amount": 0}).status_code == 422
    assert client.post(f"/api/events/{e['id']}/expenses", json={"category": "Travel", "amount": 100, "gst_amount": 200}).status_code == 422
    assert client.post("/api/events/99999/expenses", json={"category": "Travel", "amount": 100}).status_code == 404


def test_events_in_sheets_and_backup(client, db):
    import io

    from openpyxl import load_workbook

    from app.sheets.sync import build_tabs
    e = _event(client)
    _charge(client, e["id"])
    tabs = build_tabs(db)
    assert tabs["Events"][2][2] == "Mumbai Food Fest" and tabs["Events"][2][7] == 23600.0
    assert tabs["Event Charges"][2][3] == "Stall / booth fee"
    wb = load_workbook(io.BytesIO(client.get("/api/exports/all-data").content))
    assert "Events" in wb.sheetnames and "Event charges" in wb.sheetnames
