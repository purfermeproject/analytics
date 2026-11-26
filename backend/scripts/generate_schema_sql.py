"""Generate supabase/migrations/0001_schema.sql from the SQLAlchemy models.

Run after changing app/models.py:  python scripts/generate_schema_sql.py
tests/test_schema_sql.py fails if the committed migration is out of date.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy.dialects import postgresql  # noqa: E402
from sqlalchemy.schema import CreateIndex, CreateTable  # noqa: E402

from app import models  # noqa: E402,F401
from app.db import Base  # noqa: E402

TARGET = ROOT / "supabase" / "migrations" / "0001_schema.sql"
HEADER = """-- Pur' Ferme Analytics — core schema (PostgreSQL / Supabase)
-- GENERATED from backend/app/models.py by backend/scripts/generate_schema_sql.py. Do not edit by hand.
"""


def render() -> str:
    dialect = postgresql.dialect()
    parts = [HEADER, "BEGIN;\n"]
    for table in Base.metadata.sorted_tables:
        ddl = str(CreateTable(table, if_not_exists=True).compile(dialect=dialect)).strip()
        parts.append(ddl + ";\n")
        for idx in sorted(table.indexes, key=lambda i: i.name or ""):
            parts.append(str(CreateIndex(idx, if_not_exists=True).compile(dialect=dialect)).strip() + ";\n")
    parts.append("COMMIT;\n")
    return "\n".join("\n".join(line.rstrip() for line in p.splitlines()) + "\n" for p in parts)


if __name__ == "__main__":
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(render(), encoding="utf-8")
    print(f"Wrote {TARGET}")
