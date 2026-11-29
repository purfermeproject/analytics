"""Excel / CSV / PDF export of report tables.

Cells starting with = + - @ (and tab/CR) are prefixed with an apostrophe in
CSV and Excel output to prevent spreadsheet formula injection from report text.
"""
from __future__ import annotations

import csv
import io
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

BRAND = "36013F"
CREAM = "FBF3E3"
_DANGEROUS = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(v):
    if isinstance(v, str) and v.startswith(_DANGEROUS):
        try:
            float(v)
            return v
        except ValueError:
            return "'" + v
    return v


def to_csv(cols: list[str], rows: list[list]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(cols)
    for r in rows:
        w.writerow(["" if v is None else safe_cell(v) for v in r])
    return ("﻿" + buf.getvalue()).encode("utf-8")


def to_xlsx(sheets: dict[str, tuple[list[str], list[list]]], title: str = "Pur' Ferme Analytics") -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    for name, (cols, rows) in sheets.items():
        ws = wb.create_sheet(name[:31])
        ws.append([f"{title} — {name}"])
        ws["A1"].font = Font(bold=True, size=13, color=BRAND)
        ws.append([f"Generated {datetime.now():%d %b %Y %H:%M}. Blank cells mean data unavailable."])
        ws["A2"].font = Font(italic=True, size=9, color="666666")
        ws.append(cols)
        for i, _ in enumerate(cols, 1):
            c = ws.cell(row=3, column=i)
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor=BRAND)
            c.alignment = Alignment(wrap_text=True, vertical="center")
        for r in rows:
            ws.append([safe_cell(v) for v in r])
        ws.freeze_panes = "B4"
        for i, col in enumerate(cols, 1):
            width = max([len(str(col))] + [len(str(r[i - 1])) for r in rows[:200] if i - 1 < len(r) and r[i - 1] is not None])
            ws.column_dimensions[get_column_letter(i)].width = min(max(width + 2, 10), 48)
            for row in ws.iter_rows(min_row=4, min_col=i, max_col=i):
                for c in row:
                    if isinstance(c.value, float):
                        c.number_format = "#,##0.00"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


class PdfUnavailable(RuntimeError):
    pass


def to_pdf(title: str, subtitle: str, sections: list[tuple[str, list[str], list[list]]], notes: list[str] | None = None) -> bytes:
    try:
        import reportlab  # noqa: F401
    except ImportError as e:  # not installed on Vercel (see requirements-extras.txt)
        raise PdfUnavailable("PDF export is not installed on this server — download Excel instead.") from e
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm, bottomMargin=12 * mm,
                            title=title)
    ss = getSampleStyleSheet()
    h = ParagraphStyle("h", parent=ss["Title"], textColor=colors.HexColor("#" + BRAND), fontName="Times-Bold", alignment=0)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], textColor=colors.HexColor("#" + BRAND))
    small = ParagraphStyle("s", parent=ss["BodyText"], fontSize=8, textColor=colors.HexColor("#555555"))
    cell = ParagraphStyle("c", parent=ss["BodyText"], fontSize=7, leading=8.5)
    story = [Paragraph(title, h), Paragraph(subtitle, small), Spacer(1, 6)]
    for name, cols, rows in sections:
        story.append(Paragraph(name, h2))
        if not rows:
            story.append(Paragraph("No data available for this period.", small))
            continue
        data = [[Paragraph(f"<b>{c}</b>", cell) for c in cols]]
        for r in rows[:60]:
            data.append([Paragraph(_fmt(v), cell) for v in r])
        t = Table(data, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#" + CREAM)),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#DDDDDD")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        story += [t, Spacer(1, 8)]
        if len(rows) > 60:
            story.append(Paragraph(f"Showing 60 of {len(rows)} rows — download Excel for the full table.", small))
    for n in notes or []:
        story.append(Paragraph(n, small))
    doc.build(story)
    return buf.getvalue()


def _fmt(v) -> str:
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{v:,.2f}"
    if isinstance(v, int):
        return f"{v:,}"
    return str(v).replace("&", "&amp;").replace("<", "&lt;")
