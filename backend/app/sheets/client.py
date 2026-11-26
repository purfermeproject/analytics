"""Minimal Google Sheets API v4 client (server side only).

Authentication uses a Google Cloud service account. Share the master
spreadsheet with the service account's e-mail address (Editor). Credentials
come from GOOGLE_SERVICE_ACCOUNT_JSON / GOOGLE_SERVICE_ACCOUNT_FILE and are
never sent to the browser.

All writes are batched: one metadata call, at most one ``batchUpdate`` to add
missing tabs, one ``values:batchClear`` and one ``values:batchUpdate`` per sync.
Values are written with ``valueInputOption=RAW`` so text from reports is never
evaluated as a formula.
"""
from __future__ import annotations

import json
import random
import time

import httpx

from ..config import get_settings

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
BASE = "https://sheets.googleapis.com/v4/spreadsheets"


class SheetsError(Exception):
    pass


class SheetsClient:
    def __init__(self, credentials=None, http: httpx.Client | None = None, max_attempts: int = 5):
        self._creds = credentials
        self.http = http or httpx.Client(timeout=120)
        self.max_attempts = max_attempts

    @classmethod
    def from_settings(cls) -> "SheetsClient":
        from google.oauth2 import service_account

        s = get_settings()
        if s.google_service_account_json:
            info = json.loads(s.google_service_account_json)
            creds = service_account.Credentials.from_service_account_info(info, scopes=SCOPES)
        elif s.google_service_account_file:
            creds = service_account.Credentials.from_service_account_file(s.google_service_account_file, scopes=SCOPES)
        else:
            raise SheetsError("Google Sheets is not configured: set GOOGLE_SERVICE_ACCOUNT_JSON or GOOGLE_SERVICE_ACCOUNT_FILE")
        return cls(creds)

    @property
    def service_account_email(self) -> str | None:
        return getattr(self._creds, "service_account_email", None)

    def _token(self) -> str:
        from google.auth.transport.requests import Request

        if not self._creds.valid:
            self._creds.refresh(Request())
        return self._creds.token

    def _call(self, method: str, url: str, **kw) -> dict:
        for attempt in range(1, self.max_attempts + 1):
            r = self.http.request(method, url, headers={"Authorization": f"Bearer {self._token()}"}, **kw)
            if r.status_code in (429, 500, 502, 503, 504) and attempt < self.max_attempts:
                time.sleep(min(2 ** attempt + random.random(), 30))
                continue
            if r.status_code >= 400:
                raise SheetsError(f"Google Sheets API {r.status_code}: {r.text[:500]}")
            return r.json() if r.content else {}
        raise SheetsError("Google Sheets API: retries exhausted")

    def sheet_titles(self, spreadsheet_id: str) -> list[str]:
        data = self._call("GET", f"{BASE}/{spreadsheet_id}", params={"fields": "properties.title,sheets.properties.title"})
        return [s["properties"]["title"] for s in data.get("sheets", [])]

    def add_sheets(self, spreadsheet_id: str, titles: list[str]) -> None:
        if titles:
            self._call("POST", f"{BASE}/{spreadsheet_id}:batchUpdate",
                       json={"requests": [{"addSheet": {"properties": {"title": t}}} for t in titles]})

    def batch_clear(self, spreadsheet_id: str, ranges: list[str]) -> None:
        self._call("POST", f"{BASE}/{spreadsheet_id}/values:batchClear", json={"ranges": ranges})

    def batch_write(self, spreadsheet_id: str, data: list[tuple[str, list[list]]]) -> None:
        self._call("POST", f"{BASE}/{spreadsheet_id}/values:batchUpdate",
                   json={"valueInputOption": "RAW", "data": [{"range": r, "values": v} for r, v in data]})


def a1(title: str) -> str:
    return "'" + title.replace("'", "''") + "'"


