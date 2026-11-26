"""Import pipeline: dedupe, overlapping history, blank-value protection, rollback, atomicity, manual mapping."""
from datetime import date

import pytest
from sqlalchemy import func, select

from app import samples
from app.ingestion import pipeline as P
from app.models import AdPerformance, ImportError_, ImportRecord, InventorySnapshot, Product, ProductIdentifier, RecordChange, SalesPerformance

from .helpers import csv_bytes, upload


def imports_of(db, batch):
    return list(db.scalars(select(ImportRecord).where(ImportRecord.batch_id == batch.id).order_by(ImportRecord.archive_path)))


def commit_all(db, batch, **kw):
    out = []
    for imp in imports_of(db, batch):
        if imp.status in P.COMMITTABLE_STATUSES:
            out.append(P.commit_import(db, imp, **kw))
    return out


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


def google_csv(rows):
    return csv_bytes([["Campaign", "Campaign ID", "Day", "Impr.", "Clicks", "Cost", "Conversions", "Conv. value"]] + rows)


def test_zip_with_multiple_reports_imports(db):
    batch = upload(db, "SAMPLE_Amazon_October_2026.zip", samples.amazon_zip())
    imps = imports_of(db, batch)
    assert batch.status == "processed"
    assert {i.report_type for i in imps} >= {"amazon_ads_sp_campaign", "amazon_ads_sp_search_term", "amazon_seller_business_report_child_asin"}
    assert all(i.status == "ready" for i in imps)
    commit_all(db, batch)
    assert count(db, AdPerformance) == 62 + 93 + 62
    assert {i.status for i in imports_of(db, batch)} == {"committed"}
    assert batch.details["ignored"][0]["reason"] == "Worksheet has no tabular data"  # README skipped, visibly


def test_identical_file_detected_as_duplicate(db):
    data = samples.shopify_zip(date(2026, 10, 1), date(2026, 10, 10))
    commit_all(db, upload(db, "a.zip", data))
    n = count(db, SalesPerformance)
    b2 = upload(db, "a_again.zip", data)
    imps = imports_of(db, b2)
    assert {i.status for i in imps} == {"duplicate_file"}
    with pytest.raises(P.PipelineError, match="already imported"):
        P.commit_import(db, imps[0])
    imp = P.commit_import(db, imps[0], force_duplicate=True)
    assert imp.inserted_records == 0 and imp.updated_records == 0 and imp.unchanged_records > 0
    assert count(db, SalesPerformance) == n


def test_overlapping_period_updates_and_inserts_without_duplicates(db):
    first = [["Brand", "9001", f"2026-11-{d:02d}", "1000", "10", "100", "1", "300"] for d in range(1, 16)]
    commit_all(db, upload(db, "Google_Ads_1-15_Nov.csv", google_csv(first)))
    assert count(db, AdPerformance) == 15
    # Platform restated conversions for 1–15 and added 16–30
    second = [["Brand", "9001", f"2026-11-{d:02d}", "1000", "10", "100", "2", "600"] for d in range(1, 31)]
    b = upload(db, "Google_Ads_1-30_Nov.csv", google_csv(second))
    imp = imports_of(db, b)[0]
    assert imp.preview["new_records"] == 15 and imp.preview["updated_records"] == 15
    imp = P.commit_import(db, imp)
    assert (imp.inserted_records, imp.updated_records) == (15, 15)
    assert count(db, AdPerformance) == 30
    assert db.scalar(select(func.sum(AdPerformance.spend))) == 3000
    assert db.scalar(select(func.sum(AdPerformance.attributed_orders))) == 60  # latest report wins


def test_blank_values_do_not_overwrite_existing(db):
    commit_all(db, upload(db, "g1.csv", google_csv([["Brand", "9001", "2026-11-01", "1000", "10", "100", "3", "900"]])))
    partial = csv_bytes([["Campaign", "Campaign ID", "Day", "Impr.", "Clicks", "Cost", "Conversions", "Conv. value"],
                         ["Brand", "9001", "2026-11-01", "", "12", "110", "", ""]])
    imp = commit_all(db, upload(db, "g2.csv", partial))[0]
    row = db.scalar(select(AdPerformance))
    assert (row.impressions, row.clicks, row.spend, row.attributed_orders, row.attributed_revenue) == (1000, 12, 110, 3, 900)
    assert imp.updated_records == 1


def test_range_report_superseded_by_longer_report(db):
    data = samples.amazon_business_report_csv()
    commit_all(db, upload(db, "BusinessReport_2026-10-01_2026-10-15.csv", data))
    assert count(db, SalesPerformance) == 5
    b = upload(db, "BusinessReport_2026-10-01_2026-10-31.csv", data + b"\n")
    imp = imports_of(db, b)[0]
    assert imp.preview["supersedes_records"] == 5
    P.commit_import(db, imp)
    rows = list(db.scalars(select(SalesPerformance)))
    assert len(rows) == 5 and {(r.period_start, r.period_end) for r in rows} == {(date(2026, 10, 1), date(2026, 10, 31))}


def test_partial_range_overlap_requires_confirmation(db):
    data = samples.amazon_business_report_csv()
    commit_all(db, upload(db, "BusinessReport_2026-10-01_2026-10-31.csv", data))
    b = upload(db, "BusinessReport_2026-10-15_2026-11-14.csv", data + b"\n")
    imp = imports_of(db, b)[0]
    assert imp.status == "needs_review" and imp.preview["range_conflict_count"] == 5
    with pytest.raises(P.PipelineError, match="overlap"):
        P.commit_import(db, imp)
    P.commit_import(db, imp, replace_overlapping=True)
    assert count(db, SalesPerformance) == 5


def test_rollback_restores_previous_state(db):
    commit_all(db, upload(db, "g1.csv", google_csv([["Brand", "9001", "2026-11-01", "1000", "10", "100", "1", "300"]])))
    imp2 = commit_all(db, upload(db, "g2.csv", google_csv([["Brand", "9001", "2026-11-01", "1000", "10", "100", "5", "1500"],
                                                            ["Brand", "9001", "2026-11-02", "800", "8", "90", "1", "250"]])))[0]
    assert count(db, AdPerformance) == 2
    res = P.rollback_import(db, imp2)
    assert res == {"deleted": 1, "restored": 1, "reinserted": 0}
    rows = list(db.scalars(select(AdPerformance)))
    assert len(rows) == 1 and rows[0].attributed_orders == 1 and rows[0].attributed_revenue == 300
    assert db.get(ImportRecord, imp2.id).status == "rolled_back"


def test_rollback_blocked_when_later_import_changed_records(db):
    imp1 = commit_all(db, upload(db, "g1.csv", google_csv([["Brand", "9001", "2026-11-01", "1000", "10", "100", "1", "300"]])))[0]
    commit_all(db, upload(db, "g2.csv", google_csv([["Brand", "9001", "2026-11-01", "1000", "10", "100", "2", "600"]])))
    with pytest.raises(P.PipelineError, match="later imports") as exc:
        P.rollback_import(db, imp1)
    assert exc.value.details["code"] == "rollback_conflict"


def test_rollback_of_superseding_import_reinserts_old_rows(db):
    data = samples.amazon_business_report_csv()
    commit_all(db, upload(db, "BusinessReport_2026-10-01_2026-10-15.csv", data))
    imp = commit_all(db, upload(db, "BusinessReport_2026-10-01_2026-10-31.csv", data + b"\n"))[0]
    P.rollback_import(db, imp)
    rows = list(db.scalars(select(SalesPerformance)))
    assert len(rows) == 5 and {r.period_end for r in rows} == {date(2026, 10, 15)}


def test_failed_commit_leaves_existing_data_untouched(db, monkeypatch):
    commit_all(db, upload(db, "g1.csv", google_csv([["Brand", "9001", "2026-11-01", "1000", "10", "100", "1", "300"]])))
    b = upload(db, "g2.csv", google_csv([["Brand", "9001", "2026-11-01", "1000", "10", "100", "9", "999"],
                                         ["Brand", "9001", "2026-11-02", "800", "8", "90", "1", "250"]]))
    imp = imports_of(db, b)[0]
    real = P.RecordChange
    calls = {"n": 0}

    def boom(**kw):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("simulated database failure")
        return real(**kw)

    monkeypatch.setattr(P, "RecordChange", boom)
    with pytest.raises(P.PipelineError, match="rolled back"):
        P.commit_import(db, imp)
    monkeypatch.setattr(P, "RecordChange", real)
    rows = list(db.scalars(select(AdPerformance)))
    assert len(rows) == 1 and rows[0].attributed_orders == 1
    assert db.get(ImportRecord, imp.id).status == "failed"


def test_partial_import_keeps_valid_rows_and_reports_errors(db):
    data = google_csv([["Brand", "9001", "2026-11-01", "1000", "10", "100", "1", "300"],
                       ["Brand", "9001", "bad-date", "1000", "10", "100", "1", "300"]])
    imp = commit_all(db, upload(db, "g.csv", data))[0]
    assert imp.status == "partial" and imp.inserted_records == 1 and imp.failed_records == 1
    err = db.scalar(select(ImportError_).where(ImportError_.import_id == imp.id, ImportError_.severity == "error"))
    assert err.row_number == 3 and err.file_name == "g.csv" and "date" in err.reason


def test_unknown_report_manual_mapping_becomes_reusable_template(db, client):
    data = csv_bytes([["Txn Date", "Campaign Title", "Money Spent", "Views", "Taps"], ["01/11/2026", "Diwali Push", "1,200", "5000", "80"]])
    r = client.post("/api/uploads", files=[("files", ("Instamart_Ads_custom.csv", data, "text/csv"))]).json()
    imp = r["uploads"][0]["imports"][0]
    assert imp["status"] == "needs_mapping"
    detail = client.get(f"/api/imports/{imp['id']}").json()
    assert detail["preview"]["detected_columns"] == ["Txn Date", "Campaign Title", "Money Spent", "Views", "Taps"]
    body = {"name": "Instamart Ads – custom export", "source_platform": "instamart", "dataset": "ad_performance", "granularity": "campaign",
            "header_row": 0, "columns": {"date": "Txn Date", "campaign_name": "Campaign Title", "spend": "Money Spent",
                                         "impressions": "Views", "clicks": "Taps"},
            "key_fields": ["campaign_name"], "date_mode": "daily"}
    mapped = client.post(f"/api/imports/{imp['id']}/mapping", json=body).json()
    assert mapped["status"] == "ready" and mapped["preview"]["valid_records"] == 1
    assert client.post(f"/api/imports/{imp['id']}/commit", json={}).json()["inserted_records"] == 1
    # Next upload of the same layout is identified automatically
    data2 = csv_bytes([["Txn Date", "Campaign Title", "Money Spent", "Views", "Taps"], ["02/11/2026", "Diwali Push", "900", "4000", "60"]])
    r2 = client.post("/api/uploads", files=[("files", ("export (3).csv", data2, "text/csv"))]).json()
    imp2 = r2["uploads"][0]["imports"][0]
    assert imp2["status"] == "ready" and imp2["source_platform"] == "instamart"


def test_product_mapping_and_relink(db):
    commit_all(db, upload(db, "SAMPLE_Instamart_October_2026.zip", samples.instamart_zip()))
    assert db.scalar(select(func.count()).select_from(SalesPerformance).where(SalesPerformance.product_id.is_(None))) > 0
    p = Product(internal_sku="PF-CK-CHOC-150", name="Cookies")
    db.add(p)
    db.flush()
    db.add(ProductIdentifier(product_id=p.id, id_type="instamart_item_code", value="IM10001"))
    db.commit()
    n = P.relink_products(db)
    assert n > 0
    assert db.scalar(select(func.count()).select_from(InventorySnapshot).where(InventorySnapshot.product_id == p.id)) == 3


def test_audit_trail_records_changes(db):
    imp = commit_all(db, upload(db, "g1.csv", google_csv([["Brand", "9001", "2026-11-01", "1000", "10", "100", "1", "300"]])))[0]
    assert db.scalar(select(func.count()).select_from(RecordChange).where(RecordChange.import_id == imp.id, RecordChange.action == "insert")) == 1
