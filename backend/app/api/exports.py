"""Report exports: Excel, CSV, PDF summary; consolidated monthly report."""
from __future__ import annotations

import io
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from .. import reports as R
from ..auth import CurrentUser, require
from ..db import get_db
from ..exports.builders import to_csv, to_pdf, to_xlsx
from ..kpi import analytics as A
from ..kpi import periods
from ..kpi.data import Filters
from .deps import filters_dep

router = APIRouter(prefix="/api/exports", tags=["exports"])

REPORTS = {
    "platform": ("Platform performance", lambda ctx, f, db: R.platform_performance(ctx, f)),
    "monthly": ("Monthly business performance", lambda ctx, f, db: R.period_performance(ctx, "month", f.start, f.end)),
    "daily": ("Daily performance", lambda ctx, f, db: R.period_performance(ctx, "day", f.start, f.end)),
    "weekly": ("Weekly performance", lambda ctx, f, db: R.period_performance(ctx, "week", f.start, f.end)),
    "product": ("Product performance", lambda ctx, f, db: R.product_performance(ctx, f)),
    "campaign": ("Campaign performance", lambda ctx, f, db: R.campaign_performance(ctx, f)),
    "advertising": ("Advertising performance", lambda ctx, f, db: R.advertising_performance(ctx, f)),
    "profitability": ("Profitability", lambda ctx, f, db: R.profitability_table(ctx, f)),
    "inventory": ("Inventory", lambda ctx, f, db: R.inventory_table(ctx, f)),
    "import_history": ("Import history", lambda ctx, f, db: R.import_history(db)),
    "master_advertising": ("Standardised advertising data (all platforms)", lambda ctx, f, db: R.master_ads(db, 500_000, f.start, f.end)),
    "master_sales": ("Standardised sales data (all platforms)", lambda ctx, f, db: R.master_sales(db, 500_000, f.start, f.end)),
}


def _send(data: bytes, filename: str, media: str) -> StreamingResponse:
    return StreamingResponse(io.BytesIO(data), media_type=media, headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/monthly-consolidated")
def monthly_consolidated(month: str = Query(..., description="YYYY-MM"), format: str = "xlsx", db: Session = Depends(get_db),
                         _: CurrentUser = Depends(require("export"))):
    try:
        y, m = (int(x) for x in month.split("-"))
        start = date(y, m, 1)
    except ValueError as exc:
        raise HTTPException(400, "month must be YYYY-MM") from exc
    f = Filters(start, periods.month_end(start))
    ctx = A.Ctx.load(db)
    sheets = {
        "Executive Summary": R.executive_summary(ctx, f.end),
        "Daily Performance": R.period_performance(ctx, "day", f.start, f.end),
        "Platform Performance": R.platform_performance(ctx, f),
        "Product Performance": R.product_performance(ctx, f),
        "Advertising": R.advertising_performance(ctx, f),
        "Campaigns": R.campaign_performance(ctx, f),
        "Profitability": R.profitability_table(ctx, f),
        "Inventory": R.inventory_table(ctx, f),
    }
    name = f"PurFerme_Monthly_Report_{start:%Y-%m}"
    if format == "pdf":
        sec = [(k, *sheets[k]) for k in ("Executive Summary", "Platform Performance", "Profitability", "Product Performance", "Campaigns")]
        pdf = to_pdf("Pur' Ferme — Monthly Business Report", f"{start:%B %Y} · All platforms · Amounts in INR", sec,
                     A.overview(ctx, f)["notes"])
        return _send(pdf, f"{name}.pdf", "application/pdf")
    return _send(to_xlsx(sheets, f"Pur' Ferme Monthly Report {start:%b %Y}"), f"{name}.xlsx",
                 "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.get("/{report}")
def export(report: str, format: str = "xlsx", f: Filters = Depends(filters_dep), db: Session = Depends(get_db),
           _: CurrentUser = Depends(require("export"))):
    if report not in REPORTS:
        raise HTTPException(404, f"Unknown report. Available: {', '.join(REPORTS)}")
    title, fn = REPORTS[report]
    ctx = A.Ctx.load(db)
    cols, rows = fn(ctx, f, db)
    name = f"PurFerme_{report}_{f.start.isoformat()}_{f.end.isoformat()}"
    if format == "csv":
        return _send(to_csv(cols, rows), f"{name}.csv", "text/csv")
    if format == "pdf":
        return _send(to_pdf(f"Pur' Ferme — {title}", f"{f.start:%d %b %Y} – {f.end:%d %b %Y} · Amounts in INR", [(title, cols, rows)]),
                     f"{name}.pdf", "application/pdf")
    if format == "xlsx":
        return _send(to_xlsx({title: (cols, rows)}), f"{name}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    raise HTTPException(400, "format must be xlsx, csv or pdf")
