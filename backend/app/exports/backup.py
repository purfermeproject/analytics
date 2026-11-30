"""Full data backup as one Excel workbook (one sheet per kind of data)."""
from __future__ import annotations

import io
import uuid
from datetime import datetime, timezone

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models as M

SHEETS = [
    ("Recharges", M.Recharge, None),
    ("Events", M.Event, None),
    ("Event charges", M.EventExpense, None),
    ("Ad data", M.AdPerformance, None),
    ("Sales data", M.SalesPerformance, None),
    ("Settlements", M.FinancialTransaction, None),
    ("Inventory", M.InventorySnapshot, None),
    ("Products", M.Product, None),
    ("Import history", M.ImportRecord, {"preview"}),
]
SKIP_ALWAYS = {"record_key", "import_id", "last_import_id"}
HEAD = PatternFill("solid", fgColor="4B1D3F")


def _cell(v):
    if isinstance(v, uuid.UUID):
        return str(v)
    if isinstance(v, datetime):
        return v.astimezone(timezone.utc).replace(tzinfo=None) if v.tzinfo else v
    if isinstance(v, (dict, list)):
        return str(v)
    return v


def _sheet(wb: Workbook, title: str, cols: list[str], rows: list[list]) -> None:
    ws = wb.create_sheet(title)
    ws.append(cols)
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), HEAD
    for r in rows:
        ws.append([_cell(v) for v in r])
    ws.freeze_panes = "A2"
    for i, name in enumerate(cols, 1):
        ws.column_dimensions[get_column_letter(i)].width = min(max(12, len(name) + 2), 40)
    if rows:
        ws.auto_filter.ref = ws.dimensions


def build_backup(db: Session) -> bytes:
    from ..settings_store import get_setting  # noqa: PLC0415

    wb = Workbook()
    info = wb.active
    info.title = "About"
    info.append(["Pur' Ferme Analytics — full data backup"])
    info["A1"].font = Font(bold=True, size=14)
    info.append(["Created (UTC)", datetime.now(timezone.utc).replace(tzinfo=None)])
    info.append([])
    info.append(["Sheet", "Rows"])

    counts = []
    for title, model, skip in SHEETS:
        cols = [c.name for c in model.__table__.columns if c.name not in SKIP_ALWAYS and c.name not in (skip or set())]
        rows = [[getattr(o, c) for c in cols] for o in db.scalars(select(model))]
        _sheet(wb, title, cols, rows)
        counts.append((title, len(rows)))

    wallets = get_setting(db, "ad_wallets") or {}
    keys = sorted({k for w in wallets.values() if isinstance(w, dict) for k in w})
    _sheet(wb, "Wallet settings", ["ad_platform", *keys],
           [[p, *[w.get(k) for k in keys]] for p, w in wallets.items() if isinstance(w, dict)])
    counts.append(("Wallet settings", len(wallets)))

    for t, n in counts:
        info.append([t, n])
    info.column_dimensions["A"].width = 28
    info.column_dimensions["B"].width = 22
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
