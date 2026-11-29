"""Simple ad spend & recharge dashboard, recharge log and wallet settings."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import CurrentUser, audit, require
from ..db import get_db
from ..kpi.ad_wallet import ad_spend_dashboard
from ..kpi.analytics import clean
from ..models import Recharge
from ..platforms import AD_PLATFORMS
from ..settings_store import get_setting, set_setting
from .imports import schedule_sheet_sync

router = APIRouter(prefix="/api", tags=["ad spend"])


def _month(v: str | None) -> date | None:
    if not v:
        return None
    try:
        y, m = (int(x) for x in v.split("-")[:2])
        return date(y, m, 1)
    except ValueError as exc:
        raise HTTPException(400, "Months must be YYYY-MM") from exc


@router.get("/ad-spend")
def ad_spend(from_month: str | None = None, to_month: str | None = None, db: Session = Depends(get_db),
             _: CurrentUser = Depends(require("view_advertising"))):
    return clean(ad_spend_dashboard(db, _month(from_month), _month(to_month)))


class RechargeIn(BaseModel):
    recharge_date: date
    ad_platform: str
    amount: float = Field(..., gt=0)
    payment_mode: str | None = None
    reference: str | None = None
    notes: str | None = None


def _out(r: Recharge) -> dict:
    return {"id": r.id, "recharge_date": r.recharge_date.isoformat(), "ad_platform": r.ad_platform,
            "label": AD_PLATFORMS.get(r.ad_platform, r.ad_platform), "amount": r.amount, "payment_mode": r.payment_mode,
            "reference": r.reference, "notes": r.notes, "created_by": r.created_by}


@router.get("/recharges")
def list_recharges(db: Session = Depends(get_db), _: CurrentUser = Depends(require("view_advertising"))):
    rows = db.scalars(select(Recharge).order_by(Recharge.recharge_date.desc(), Recharge.id.desc()))
    return {"items": [_out(r) for r in rows], "ad_platforms": AD_PLATFORMS}


@router.post("/recharges")
def add_recharge(body: RechargeIn, request: Request, background: BackgroundTasks, db: Session = Depends(get_db), user: CurrentUser = Depends(require("manage_recharges"))):
    if body.ad_platform not in AD_PLATFORMS:
        raise HTTPException(400, "Unknown ad platform")
    r = Recharge(**body.model_dump(), created_by=user.email)
    db.add(r)
    db.commit()
    audit(db, user, "recharge_add", "recharge", str(r.id), {"platform": r.ad_platform, "amount": r.amount, "date": str(r.recharge_date)}, request)
    out = _out(r)
    schedule_sheet_sync(background, db)
    return out


@router.put("/recharges/{rid}")
def edit_recharge(rid: int, body: RechargeIn, request: Request, background: BackgroundTasks, db: Session = Depends(get_db), user: CurrentUser = Depends(require("manage_recharges"))):
    r = db.get(Recharge, rid)
    if not r:
        raise HTTPException(404, "Recharge not found")
    if body.ad_platform not in AD_PLATFORMS:
        raise HTTPException(400, "Unknown ad platform")
    for k, v in body.model_dump().items():
        setattr(r, k, v)
    db.commit()
    audit(db, user, "recharge_edit", "recharge", str(rid), body.model_dump(mode="json"), request)
    out = _out(r)
    schedule_sheet_sync(background, db)
    return out


@router.delete("/recharges/{rid}")
def delete_recharge(rid: int, request: Request, background: BackgroundTasks, db: Session = Depends(get_db), user: CurrentUser = Depends(require("manage_recharges"))):
    r = db.get(Recharge, rid)
    if r:
        audit(db, user, "recharge_delete", "recharge", str(rid), _out(r), request)
        db.delete(r)
        db.commit()
        schedule_sheet_sync(background, db)
    return {"deleted": bool(r)}


class WalletIn(BaseModel):
    gst_rate: float = Field(18.0, ge=0, le=100)
    opening_balance: float = 0.0


@router.put("/ad-wallets/{ad_platform}")
def set_wallet(ad_platform: str, body: WalletIn, request: Request, background: BackgroundTasks, db: Session = Depends(get_db),
               user: CurrentUser = Depends(require("manage_recharges"))):
    if ad_platform not in AD_PLATFORMS:
        raise HTTPException(404, "Unknown ad platform")
    w = get_setting(db, "ad_wallets") or {}
    w[ad_platform] = body.model_dump()
    set_setting(db, "ad_wallets", w, user.email)
    audit(db, user, "ad_wallet_update", "setting", ad_platform, body.model_dump(), request)
    schedule_sheet_sync(background, db)
    return w[ad_platform]
