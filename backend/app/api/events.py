"""Physical events and their charges (entered by hand).

Each event has any number of expense lines. Totals: cost per event, cost by category, sales at the event,
net (sales − cost). paid_by records who paid each charge ("Company" or a person) so reimbursements can be
tracked later.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import CurrentUser, audit, require
from ..db import get_db
from ..models import Event, EventExpense
from .imports import schedule_sheet_sync

router = APIRouter(prefix="/api", tags=["events"])

EVENT_TYPES = ["Exhibition / trade fair", "Pop-up stall", "Flea market", "Sampling", "Corporate / B2B", "Workshop", "Other"]
EXPENSE_CATEGORIES = ["Stall / booth fee", "Travel", "Stay", "Food", "Transport / logistics", "Staff / promoters",
                      "Samples / free product", "Printing / branding", "Setup / decor", "Equipment rental", "Other"]
STATUSES = ["planned", "done", "cancelled"]
PAYMENT_MODES = ["Bank transfer", "UPI", "Card", "Cash", "Other"]


def _f(v):
    return None if v is None else float(v)


class EventIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    start_date: date
    end_date: date | None = None
    city: str | None = Field(None, max_length=120)
    venue: str | None = Field(None, max_length=200)
    event_type: str | None = Field(None, max_length=60)
    status: str = "done"
    sales_amount: float | None = Field(None, ge=0)
    orders: float | None = Field(None, ge=0)
    notes: str | None = None

    @field_validator("status")
    @classmethod
    def _status(cls, v):
        if v not in STATUSES:
            raise ValueError(f"status must be one of {STATUSES}")
        return v

    @field_validator("end_date")
    @classmethod
    def _end(cls, v, info):
        start = info.data.get("start_date")
        if v and start and v < start:
            raise ValueError("End date is before the start date")
        return v


class ExpenseIn(BaseModel):
    expense_date: date | None = None
    category: str = Field(min_length=1, max_length=60)
    description: str | None = Field(None, max_length=300)
    amount: float = Field(gt=0)
    gst_amount: float | None = Field(None, ge=0)
    payment_mode: str | None = Field(None, max_length=40)
    paid_by: str = Field("Company", min_length=1, max_length=120)
    reference: str | None = Field(None, max_length=200)
    notes: str | None = None

    @field_validator("gst_amount")
    @classmethod
    def _gst(cls, v, info):
        amt = info.data.get("amount")
        if v is not None and amt is not None and v > amt:
            raise ValueError("GST cannot be more than the amount")
        return v


def _expense_out(x: EventExpense) -> dict:
    return {"id": x.id, "event_id": x.event_id, "expense_date": x.expense_date, "category": x.category, "description": x.description,
            "amount": _f(x.amount), "gst_amount": _f(x.gst_amount), "payment_mode": x.payment_mode, "paid_by": x.paid_by,
            "reference": x.reference, "notes": x.notes, "created_by": x.created_by}


def _event_out(e: Event, expenses: list[EventExpense]) -> dict:
    cost = sum(float(x.amount) for x in expenses)
    gst = sum(float(x.gst_amount) for x in expenses if x.gst_amount is not None)
    personal = sum(float(x.amount) for x in expenses if (x.paid_by or "Company").strip().lower() != "company")
    sales = _f(e.sales_amount)
    return {"id": e.id, "name": e.name, "start_date": e.start_date, "end_date": e.end_date, "city": e.city, "venue": e.venue,
            "event_type": e.event_type, "status": e.status, "sales_amount": sales, "orders": _f(e.orders), "notes": e.notes,
            "cost": cost if expenses else None, "gst": gst or None, "expense_count": len(expenses),
            "paid_personally": personal or None,
            "net": (sales - cost) if sales is not None else None,
            "sales_per_rupee": (sales / cost) if sales is not None and cost else None}


def events_summary(db: Session, start: date | None = None, end: date | None = None) -> dict:
    q = select(Event).order_by(Event.start_date.desc(), Event.id.desc())
    if start:
        q = q.where(Event.start_date >= start)
    if end:
        q = q.where(Event.start_date <= end)
    events = list(db.scalars(q))
    by_event: dict[int, list[EventExpense]] = defaultdict(list)
    if events:
        ids = [e.id for e in events]
        for x in db.scalars(select(EventExpense).where(EventExpense.event_id.in_(ids))):
            by_event[x.event_id].append(x)
    items = [_event_out(e, by_event[e.id]) for e in events]
    counted = [i for i in items if i["status"] != "cancelled" or i["cost"]]
    cats: dict[str, float] = defaultdict(float)
    for e in events:
        for x in by_event[e.id]:
            cats[x.category] += float(x.amount)
    cost = sum(i["cost"] or 0 for i in counted)
    sales_items = [i for i in counted if i["sales_amount"] is not None]
    sales = sum(i["sales_amount"] for i in sales_items) if sales_items else None
    cost_with_sales = sum(i["cost"] or 0 for i in sales_items)
    return {
        "items": items,
        "totals": {"events": len([i for i in items if i["status"] != "cancelled"]), "cost": cost if any(i["cost"] for i in items) else None,
                   "gst": sum(i["gst"] or 0 for i in items) or None, "sales": sales,
                   "net": (sales - cost_with_sales) if sales is not None else None,
                   "paid_personally": sum(i["paid_personally"] or 0 for i in items) or None,
                   "orders": sum(i["orders"] for i in counted if i["orders"] is not None) if any(i["orders"] is not None for i in counted) else None},
        "by_category": sorted(({"category": k, "amount": v} for k, v in cats.items()), key=lambda r: -r["amount"]),
        "options": {"event_types": EVENT_TYPES, "categories": EXPENSE_CATEGORIES, "statuses": STATUSES, "payment_modes": PAYMENT_MODES},
        "notes": ["Net = sales at the event − all its charges (events without sales entered are not in Net).",
                  "Charges are amounts paid including GST. 'Paid personally' = charges where Paid by is not 'Company'."],
    }


def _month(v: str | None, end: bool = False) -> date | None:
    """'2026-07' -> 1 Jul 2026 (or 31 Jul 2026 with end=True)."""
    import calendar
    if not v:
        return None
    try:
        y, m = (int(x) for x in v.split("-")[:2])
        return date(y, m, calendar.monthrange(y, m)[1] if end else 1)
    except ValueError as exc:
        raise HTTPException(400, "Months must look like 2026-07") from exc


@router.get("/events")
def list_events(from_month: str | None = None, to_month: str | None = None, db: Session = Depends(get_db),
                _: CurrentUser = Depends(require("view_advertising"))):
    return events_summary(db, _month(from_month), _month(to_month, end=True))


@router.get("/events/{eid}")
def get_event(eid: int, db: Session = Depends(get_db), _: CurrentUser = Depends(require("view_advertising"))):
    e = db.get(Event, eid)
    if not e:
        raise HTTPException(404, "Event not found")
    xs = list(db.scalars(select(EventExpense).where(EventExpense.event_id == eid)
                         .order_by(EventExpense.expense_date.is_(None), EventExpense.expense_date, EventExpense.id)))
    return {**_event_out(e, xs), "expenses": [_expense_out(x) for x in xs]}


@router.post("/events")
def add_event(body: EventIn, request: Request, background: BackgroundTasks, db: Session = Depends(get_db),
              user: CurrentUser = Depends(require("manage_events"))):
    e = Event(**body.model_dump(), created_by=user.email)
    db.add(e)
    db.commit()
    audit(db, user, "event_add", "event", str(e.id), body.model_dump(mode="json"), request)
    out = _event_out(e, [])
    schedule_sheet_sync(background, db)
    return out


@router.put("/events/{eid}")
def edit_event(eid: int, body: EventIn, request: Request, background: BackgroundTasks, db: Session = Depends(get_db),
               user: CurrentUser = Depends(require("manage_events"))):
    e = db.get(Event, eid)
    if not e:
        raise HTTPException(404, "Event not found")
    for k, v in body.model_dump().items():
        setattr(e, k, v)
    db.commit()
    audit(db, user, "event_edit", "event", str(eid), body.model_dump(mode="json"), request)
    schedule_sheet_sync(background, db)
    return get_event(eid, db)


@router.delete("/events/{eid}")
def delete_event(eid: int, request: Request, background: BackgroundTasks, db: Session = Depends(get_db),
                 user: CurrentUser = Depends(require("manage_events"))):
    e = db.get(Event, eid)
    if e:
        xs = list(db.scalars(select(EventExpense).where(EventExpense.event_id == eid)))
        audit(db, user, "event_delete", "event", str(eid),
              {"name": e.name, "start_date": str(e.start_date), "expenses": [_expense_out(x) | {"expense_date": str(x.expense_date)} for x in xs]},
              request)
        from sqlalchemy import delete
        db.execute(delete(EventExpense).where(EventExpense.event_id == eid))
        db.delete(e)
        db.commit()
        schedule_sheet_sync(background, db)
    return {"deleted": bool(e)}


@router.post("/events/{eid}/expenses")
def add_expense(eid: int, body: ExpenseIn, request: Request, background: BackgroundTasks, db: Session = Depends(get_db),
                user: CurrentUser = Depends(require("manage_events"))):
    if not db.get(Event, eid):
        raise HTTPException(404, "Event not found")
    x = EventExpense(event_id=eid, **body.model_dump(), created_by=user.email)
    db.add(x)
    db.commit()
    audit(db, user, "event_expense_add", "event_expense", str(x.id), {"event_id": eid, **body.model_dump(mode="json")}, request)
    out = _expense_out(x)
    schedule_sheet_sync(background, db)
    return out


@router.put("/event-expenses/{xid}")
def edit_expense(xid: int, body: ExpenseIn, request: Request, background: BackgroundTasks, db: Session = Depends(get_db),
                 user: CurrentUser = Depends(require("manage_events"))):
    x = db.get(EventExpense, xid)
    if not x:
        raise HTTPException(404, "Charge not found")
    for k, v in body.model_dump().items():
        setattr(x, k, v)
    db.commit()
    audit(db, user, "event_expense_edit", "event_expense", str(xid), body.model_dump(mode="json"), request)
    out = _expense_out(x)
    schedule_sheet_sync(background, db)
    return out


@router.delete("/event-expenses/{xid}")
def delete_expense(xid: int, request: Request, background: BackgroundTasks, db: Session = Depends(get_db),
                   user: CurrentUser = Depends(require("manage_events"))):
    x = db.get(EventExpense, xid)
    if x:
        audit(db, user, "event_expense_delete", "event_expense", str(xid), _expense_out(x) | {"expense_date": str(x.expense_date)}, request)
        db.delete(x)
        db.commit()
        schedule_sheet_sync(background, db)
    return {"deleted": bool(x)}
