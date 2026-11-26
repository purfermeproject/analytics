"""Loading built-in templates from JSON and active templates from the database."""
from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ReportTemplate
from .templates import TemplateDef

BUILTIN_DIR = Path(__file__).resolve().parent.parent / "templates"


def load_builtin_templates() -> list[TemplateDef]:
    out: list[TemplateDef] = []
    for path in sorted(BUILTIN_DIR.glob("*.json")):
        for item in json.loads(path.read_text(encoding="utf-8")):
            out.append(TemplateDef.model_validate(item))
    return out


def seed_templates(db: Session) -> int:
    """Insert or refresh built-in templates. Templates edited by users
    (is_builtin=False) are never overwritten; a verified built-in keeps its
    verification status."""
    count = 0
    existing = {t.key: t for t in db.scalars(select(ReportTemplate))}
    for t in load_builtin_templates():
        row = existing.get(t.key)
        definition = t.model_dump(mode="json")
        if row is None:
            db.add(ReportTemplate(
                key=t.key, name=t.name, source_platform=t.source_platform, dataset=t.dataset,
                granularity=t.granularity, verification=t.verification, is_builtin=True, definition=definition,
            ))
            count += 1
        elif row.is_builtin and row.definition != definition and row.verification != "verified":
            row.definition, row.name, row.granularity = definition, t.name, t.granularity
            row.version += 1
            count += 1
    db.commit()
    return count


def to_def(row: ReportTemplate) -> TemplateDef:
    data = dict(row.definition)
    data.update(key=row.key, name=row.name, source_platform=row.source_platform, dataset=row.dataset,
                granularity=row.granularity, verification=row.verification)
    return TemplateDef.model_validate(data)


def active_templates(db: Session) -> list[tuple[ReportTemplate, TemplateDef]]:
    rows = db.scalars(select(ReportTemplate).where(ReportTemplate.is_active.is_(True)).order_by(ReportTemplate.id))
    return [(r, to_def(r)) for r in rows]
