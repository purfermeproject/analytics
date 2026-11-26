"""Shared request parsing for analytics endpoints."""
from __future__ import annotations

from datetime import date

from fastapi import HTTPException, Query

from ..kpi import periods
from ..kpi.data import Filters


def _split(v: str | None) -> list[str] | None:
    if not v:
        return None
    items = [x.strip() for x in v.split(",") if x.strip()]
    return items or None


def filters_dep(
    period: str = Query("last_30_days", description="Period preset or 'custom'"),
    start: date | None = None,
    end: date | None = None,
    channels: str | None = Query(None, description="Comma-separated sales channels"),
    ad_platforms: str | None = Query(None, description="Comma-separated ad platforms"),
    products: str | None = Query(None, description="Comma-separated product IDs"),
    categories: str | None = None,
) -> Filters:
    try:
        if start and end and period != "custom":
            period = "custom"
        s, e = periods.resolve_period(period, start, end)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    try:
        pids = [int(x) for x in _split(products) or []] or None
    except ValueError as exc:
        raise HTTPException(400, "products must be numeric IDs") from exc
    return Filters(s, e, _split(channels), _split(ad_platforms), pids, _split(categories))
