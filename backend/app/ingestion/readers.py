"""Read CSV / TSV / XLSX / XLS files into raw grids (no header assumptions).

Reports frequently contain preamble lines (titles, date ranges, account names)
above the real header and summary rows below the data, so every sheet is read
as a raw grid of strings / native values. Header detection happens later in
:mod:`identify`.
"""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import datetime

import pandas as pd

from ..config import get_settings
from .safe_zip import ExtractedFile, UnsafeArchiveError, check_xlsx_container


@dataclass
class RawSheet:
    file: ExtractedFile
    sheet_name: str | None
    grid: pd.DataFrame  # object dtype, integer column labels, no header

    @property
    def label(self) -> str:
        return f"{self.file.archive_path}" + (f" [{self.sheet_name}]" if self.sheet_name else "")


class ReadError(Exception):
    pass


def _decode(data: bytes) -> str:
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16")
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ReadError("Could not decode text file")


def _sniff_delimiter(text: str, ext: str) -> str:
    if ext == ".tsv":
        return "\t"
    sample = "\n".join(text.splitlines()[:50])
    counts = {d: sample.count(d) for d in (",", "\t", ";", "|")}
    try:
        return csv.Sniffer().sniff(sample, delimiters=",\t;|").delimiter
    except csv.Error:
        return max(counts, key=counts.get) if any(counts.values()) else ","


def _grid(rows: list[list]) -> pd.DataFrame:
    width = max((len(r) for r in rows), default=0)
    padded = [list(r) + [None] * (width - len(r)) for r in rows]
    df = pd.DataFrame(padded, dtype=object)
    df.columns = range(df.shape[1])
    return df


def _trim(rows: list[list]) -> list[list]:
    """Drop fully empty trailing rows and columns."""
    def empty(v) -> bool:
        return v is None or (isinstance(v, str) and v.strip() == "")

    while rows and all(empty(v) for v in rows[-1]):
        rows.pop()
    if not rows:
        return rows
    width = max(len(r) for r in rows)
    while width > 0 and all(empty(r[width - 1]) if len(r) >= width else True for r in rows):
        width -= 1
    return [r[:width] for r in rows]


def read_csv(file: ExtractedFile) -> list[RawSheet]:
    text = _decode(file.data)
    delim = _sniff_delimiter(text, file.extension)
    limit = get_settings().max_rows_per_sheet
    rows: list[list] = []
    for i, row in enumerate(csv.reader(io.StringIO(text), delimiter=delim)):
        if i >= limit:
            raise ReadError(f"File has more than {limit} rows")
        rows.append([c if c != "" else None for c in row])
    rows = _trim(rows)
    if not rows:
        return []
    return [RawSheet(file, None, _grid(rows))]


def read_xlsx(file: ExtractedFile) -> list[RawSheet]:
    from openpyxl import load_workbook

    check_xlsx_container(file.data)
    limit = get_settings().max_rows_per_sheet
    try:
        wb = load_workbook(io.BytesIO(file.data), read_only=True, data_only=True)
    except UnsafeArchiveError:
        raise
    except Exception as exc:  # openpyxl raises many types for corrupt files
        raise ReadError(f"Could not open Excel workbook: {exc}") from exc
    sheets: list[RawSheet] = []
    try:
        for ws in wb.worksheets:
            if getattr(ws, "sheet_state", "visible") != "visible":
                continue
            rows = []
            for i, row in enumerate(ws.iter_rows(values_only=True)):
                if i >= limit:
                    raise ReadError(f"Sheet '{ws.title}' has more than {limit} rows")
                rows.append(list(row))
            rows = _trim(rows)
            if rows:
                sheets.append(RawSheet(file, ws.title, _grid(rows)))
    finally:
        wb.close()
    return sheets


def read_xls(file: ExtractedFile) -> list[RawSheet]:
    import xlrd

    try:
        book = xlrd.open_workbook(file_contents=file.data, on_demand=True)
    except Exception as exc:
        # Some platforms export HTML or CSV with an .xls extension
        head = file.data[:512].lstrip().lower()
        if head.startswith((b"<html", b"<!doctype", b"<table")):
            try:
                tables = pd.read_html(io.BytesIO(file.data))
            except Exception as html_exc:  # pragma: no cover - depends on lxml
                raise ReadError(f"HTML-based .xls could not be parsed: {html_exc}") from html_exc
            out = []
            for i, t in enumerate(tables):
                rows = [list(t.columns)] + t.astype(object).where(t.notna(), None).values.tolist()
                out.append(RawSheet(file, f"Table {i + 1}", _grid(_trim(rows))))
            return out
        try:
            return read_csv(file)
        except Exception:
            raise ReadError(f"Could not open .xls workbook: {exc}") from exc
    sheets = []
    for sh in book.sheets():
        rows = []
        for r in range(sh.nrows):
            vals = []
            for c in range(sh.ncols):
                cell = sh.cell(r, c)
                if cell.ctype == xlrd.XL_CELL_DATE:
                    try:
                        vals.append(datetime(*xlrd.xldate_as_tuple(cell.value, book.datemode)))
                    except Exception:
                        vals.append(cell.value)
                elif cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                    vals.append(None)
                else:
                    vals.append(cell.value)
            rows.append(vals)
        rows = _trim(rows)
        if rows:
            sheets.append(RawSheet(file, sh.name, _grid(rows)))
    return sheets


def read_tables(file: ExtractedFile) -> list[RawSheet]:
    ext = file.extension
    if ext in (".csv", ".tsv", ".txt"):
        return read_csv(file)
    if ext == ".xlsx":
        return read_xlsx(file)
    if ext == ".xls":
        return read_xls(file)
    raise ReadError(f"Unsupported file type {ext}")
