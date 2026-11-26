"""Google Sheets sync with a fake API client: batching, idempotency, failure handling."""
from app import samples
from app.models import SheetSyncRun
from app.settings_store import set_setting
from app.sheets.client import SheetsError
from app.sheets.sync import TABS, build_tabs, run_sync

from .helpers import upload
from .test_pipeline import commit_all


class FakeSheets:
    def __init__(self, fail=False):
        self.sheets: dict[str, list] = {"Notes": [["keep me"]]}
        self.calls: list[str] = []
        self.fail = fail

    def sheet_titles(self, sid):
        self.calls.append("get")
        return list(self.sheets)

    def add_sheets(self, sid, titles):
        if not titles:
            return  # the real client makes no request when nothing is missing
        self.calls.append("add")
        for t in titles:
            self.sheets[t] = []

    def batch_clear(self, sid, ranges):
        self.calls.append("clear")
        for r in ranges:
            self.sheets[r.strip("'")] = []

    def batch_write(self, sid, data):
        self.calls.append("write")
        if self.fail:
            raise SheetsError("Google Sheets API 503: backend error")
        for rng, values in data:
            self.sheets[rng.split("!")[0].strip("'")] = values


def test_sync_creates_all_tabs_in_few_requests(db):
    commit_all(db, upload(db, "SAMPLE_Shopify_October_2026.zip", samples.shopify_zip()))
    set_setting(db, "sheets", {"spreadsheet_id": "abc", "auto_sync": True})
    fake = FakeSheets()
    run = run_sync(db, "manual", client=fake)
    assert run.status == "success"
    assert fake.calls == ["get", "add", "clear", "write"]
    assert set(TABS) <= set(fake.sheets) and fake.sheets["Notes"] == [["keep me"]]
    assert len(fake.sheets["Master Sales Data"]) == 2 + run.tabs["Master Sales Data"] > 2
    first = {k: len(v) for k, v in fake.sheets.items()}
    run_sync(db, "manual", client=fake)
    assert {k: len(v) for k, v in fake.sheets.items()} == first  # idempotent, no duplicated rows
    assert fake.calls[-3:] == ["get", "clear", "write"]  # tabs not re-created


def test_sync_failure_recorded_for_retry(db):
    set_setting(db, "sheets", {"spreadsheet_id": "abc", "auto_sync": True})
    run = run_sync(db, "auto", client=FakeSheets(fail=True))
    assert run.status == "failed" and "503" in run.error
    assert db.query(SheetSyncRun).count() == 1


def test_sync_skipped_when_not_configured(db):
    assert run_sync(db, "manual", client=FakeSheets()).status == "skipped"


def test_tabs_have_headers_even_without_data(db):
    tabs = build_tabs(db)
    assert set(tabs) == set(TABS) and all(len(v) >= 2 for v in tabs.values())
