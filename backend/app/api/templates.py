"""Report template (mapping) management."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import CurrentUser, audit, require
from ..db import get_db
from ..ingestion.templates import TemplateDef
from ..models import ImportRecord, ReportTemplate

router = APIRouter(prefix="/api/templates", tags=["templates"])


def _out(t: ReportTemplate, usage: int | None = None) -> dict:
    return {"id": t.id, "key": t.key, "name": t.name, "source_platform": t.source_platform, "dataset": t.dataset,
            "granularity": t.granularity, "verification": t.verification, "is_builtin": t.is_builtin, "is_active": t.is_active,
            "version": t.version, "definition": t.definition, "created_by": t.created_by, "updated_at": t.updated_at, "imports": usage}


@router.get("")
def list_templates(db: Session = Depends(get_db), _: CurrentUser = Depends(require("view_imports"))):
    usage = {}
    for tid in db.scalars(select(ImportRecord.template_id).where(ImportRecord.status.in_(("committed", "partial")))):
        usage[tid] = usage.get(tid, 0) + 1
    rows = db.scalars(select(ReportTemplate).order_by(ReportTemplate.source_platform, ReportTemplate.name))
    return {"items": [_out(t, usage.get(t.id, 0)) for t in rows]}


@router.get("/{template_id}")
def get_template(template_id: int, db: Session = Depends(get_db), _: CurrentUser = Depends(require("view_imports"))):
    t = db.get(ReportTemplate, template_id)
    if not t:
        raise HTTPException(404, "Template not found")
    return _out(t)


class TemplateUpdate(BaseModel):
    name: str | None = None
    is_active: bool | None = None
    verification: str | None = None  # unverified | verified | user
    definition: dict | None = None


@router.put("/{template_id}")
def update_template(template_id: int, body: TemplateUpdate, request: Request, db: Session = Depends(get_db),
                    user: CurrentUser = Depends(require("manage_mappings"))):
    t = db.get(ReportTemplate, template_id)
    if not t:
        raise HTTPException(404, "Template not found")
    if body.definition is not None:
        data = {**body.definition, "key": t.key, "source_platform": t.source_platform, "dataset": t.dataset}
        try:
            tdef = TemplateDef.model_validate(data)
        except Exception as exc:
            raise HTTPException(400, f"Invalid template: {exc}") from exc
        t.definition = tdef.model_dump(mode="json")
        t.granularity = tdef.granularity
        t.version += 1
        t.is_builtin = False  # edited: never overwritten by built-in refresh
    if body.name:
        t.name = body.name
    if body.is_active is not None:
        t.is_active = body.is_active
    if body.verification in ("unverified", "verified", "user"):
        t.verification = body.verification
    db.commit()
    audit(db, user, "template_update", "report_template", t.key, body.model_dump(exclude={"definition"}), request)
    return _out(t)
