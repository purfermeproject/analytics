"""Ad spend tracker: filled from imported reports; user's recharges/settings/manual rows preserved on update."""
import io
from datetime import date

from openpyxl import load_workbook

from app import samples


def _upload(client, name, data):
    r = client.post("/api/uploads", files=[("files", (name, data, "application/zip"))], data={"auto_commit": "true"})
    assert r.status_code == 200


def test_tracker_new_and_update(client):
    _upload(client, "SAMPLE_Meta.zip", samples.meta_zip(date(2026, 10, 1), date(2026, 10, 31)))
    r = client.get("/api/exports/ad-spend-tracker")
    assert r.status_code == 200 and r.content[:2] == b"PK"
    wb = load_workbook(io.BytesIO(r.content))
    ad = wb["Ad Data"]
    meta_rows = [row for row in ad.iter_rows(min_row=2, max_col=11, values_only=True) if row[0] == "Meta Ads"]
    assert len(meta_rows) == 62 and all(str(row[10]).startswith("Imported: ") for row in meta_rows)
    assert {"Dashboard", "Monthly Summary", "Recharge Log", "Settings", "How to use"} <= set(wb.sheetnames)

    # user edits: a recharge, a GST change, a manual Amazon row, and a manual Meta row for an already-imported month
    wb["Recharge Log"]["A2"], wb["Recharge Log"]["B2"], wb["Recharge Log"]["C2"] = date(2026, 10, 3), "Meta Ads", 30000
    wb["Settings"]["B6"] = 0.12
    n = 2 + len(meta_rows)
    for j, v in enumerate(["Amazon Ads", date(2026, 10, 1), date(2026, 10, 31), "All campaigns", 5000, None, None, None, None, None, "typed"], 1):
        ad.cell(row=n, column=j, value=v)
    for j, v in enumerate(["Meta Ads", date(2026, 10, 1), date(2026, 10, 31), "typed meta", 999, None, None, None, None, None, "typed"], 1):
        ad.cell(row=n + 1, column=j, value=v)
    buf = io.BytesIO()
    wb.save(buf)

    r2 = client.post("/api/exports/ad-spend-tracker", files=[("tracker", ("t.xlsx", buf.getvalue(), "application/octet-stream"))])
    assert r2.status_code == 200, r2.text
    assert "manual_rows_kept=1" in r2.headers["X-Tracker-Stats"] and "manual_rows_replaced=1" in r2.headers["X-Tracker-Stats"]
    wb2 = load_workbook(io.BytesIO(r2.content))
    rows = list(wb2["Ad Data"].iter_rows(min_row=2, max_col=11, values_only=True))
    assert sum(1 for x in rows if x[0] == "Meta Ads") == 62                 # no duplicates after re-import
    assert any(x[0] == "Amazon Ads" and x[4] == 5000 for x in rows)         # typed row kept
    assert not any(x[3] == "typed meta" for x in rows)                      # typed row superseded by imported month
    assert wb2["Recharge Log"]["C2"].value == 30000 and wb2["Settings"]["B6"].value == 0.12


def test_tracker_rejects_bad_file(client):
    r = client.post("/api/exports/ad-spend-tracker", files=[("tracker", ("t.xlsx", b"not excel", "application/octet-stream"))])
    assert r.status_code == 400
