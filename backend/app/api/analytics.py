"""Analytics endpoints (dashboards)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import CurrentUser, require
from ..db import get_db
from ..kpi import analytics as A
from ..kpi.data import Filters
from ..models import Product
from ..platforms import AD_PLATFORMS, PLATFORM_DASHBOARDS, SALES_CHANNELS
from .deps import filters_dep

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


def _ctx(db: Session) -> A.Ctx:
    return A.Ctx.load(db)


@router.get("/filters")
def filter_options(db: Session = Depends(get_db), _: CurrentUser = Depends(require("view_overview"))):
    cats = list(db.scalars(select(Product.category).where(Product.category.is_not(None)).distinct()))
    prods = [{"id": p.id, "name": p.name, "category": p.category, "internal_sku": p.internal_sku}
             for p in db.scalars(select(Product).where(Product.status == "active").order_by(Product.name))]
    return {"channels": [{"key": k, "label": v} for k, v in SALES_CHANNELS.items()],
            "ad_platforms": [{"key": k, "label": v} for k, v in AD_PLATFORMS.items()],
            "platform_dashboards": [{"key": k, "label": v["label"]} for k, v in PLATFORM_DASHBOARDS.items()],
            "categories": sorted(cats), "products": prods}


@router.get("/overview")
def overview(f: Filters = Depends(filters_dep), compare: str = "previous_period", db: Session = Depends(get_db),
             _: CurrentUser = Depends(require("view_overview"))):
    return A.clean(A.overview(_ctx(db), f, compare))


@router.get("/sales")
def sales(f: Filters = Depends(filters_dep), grain: str | None = None, compare: str = "previous_period",
          db: Session = Depends(get_db), _: CurrentUser = Depends(require("view_sales"))):
    return A.clean(A.sales_view(_ctx(db), f, grain, compare))


@router.get("/advertising")
def advertising(f: Filters = Depends(filters_dep), grain: str | None = None, compare: str = "previous_period",
                db: Session = Depends(get_db), _: CurrentUser = Depends(require("view_advertising"))):
    return A.clean(A.advertising_view(_ctx(db), f, grain, compare))


@router.get("/platforms")
def platforms(f: Filters = Depends(filters_dep), db: Session = Depends(get_db), _: CurrentUser = Depends(require("view_platforms"))):
    return A.clean(A.platforms_view(_ctx(db), f))


@router.get("/platforms/{key}")
def platform_detail(key: str, f: Filters = Depends(filters_dep), db: Session = Depends(get_db),
                    _: CurrentUser = Depends(require("view_platforms"))):
    try:
        return A.clean(A.platform_detail(_ctx(db), f, key))
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get("/products")
def products(f: Filters = Depends(filters_dep), db: Session = Depends(get_db), _: CurrentUser = Depends(require("view_products"))):
    return A.clean(A.products(_ctx(db), f))


@router.get("/campaigns")
def campaigns(f: Filters = Depends(filters_dep), level: str = Query("campaign"), db: Session = Depends(get_db),
              _: CurrentUser = Depends(require("view_advertising"))):
    try:
        return A.clean(A.campaigns(_ctx(db), f, level))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/profitability")
def profitability(f: Filters = Depends(filters_dep), by: str = "channel", db: Session = Depends(get_db),
                  _: CurrentUser = Depends(require("view_profitability"))):
    return A.clean(A.profitability(_ctx(db), f, "product" if by == "product" else "channel"))


@router.get("/inventory")
def inventory(f: Filters = Depends(filters_dep), db: Session = Depends(get_db), _: CurrentUser = Depends(require("view_inventory"))):
    return A.clean(A.inventory(_ctx(db), f))


@router.get("/growth")
def growth(f: Filters = Depends(filters_dep), grain: str = "month", calendar: str = "fiscal", db: Session = Depends(get_db),
           _: CurrentUser = Depends(require("view_growth"))):
    if grain not in ("day", "week", "month", "quarter", "year"):
        raise HTTPException(400, "Invalid grain")
    return A.clean(A.growth(_ctx(db), f, grain, calendar != "calendar"))


@router.get("/freshness")
def freshness(db: Session = Depends(get_db), _: CurrentUser = Depends(require("view_overview"))):
    return A.clean(A.freshness(db))
