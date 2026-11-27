"""Apply SQL migrations (supabase/migrations/*.sql) to a plain PostgreSQL database.

Applied files are recorded in schema_migrations. Files that start with the line
'-- supabase-only' (row-level security for the Supabase Data API) are skipped on
databases that are not Supabase.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Engine

log = logging.getLogger("purferme.migrate")
DEFAULT_DIR = Path(__file__).resolve().parents[2] / "supabase" / "migrations"


def is_supabase(conn) -> bool:
    return bool(conn.execute(text("SELECT 1 FROM information_schema.schemata WHERE schema_name = 'storage'")).first()
                and conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname = 'authenticated'")).first())


def run_migrations(engine: Engine, directory: str | Path | None = None) -> list[str]:
    if engine.dialect.name != "postgresql":
        return []
    d = Path(directory or os.environ.get("MIGRATIONS_DIR") or DEFAULT_DIR)
    if not d.is_dir():
        raise RuntimeError(f"Migrations folder not found: {d}")
    applied: list[str] = []
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE IF NOT EXISTS schema_migrations (name VARCHAR(200) PRIMARY KEY, "
                          "applied_at TIMESTAMPTZ NOT NULL DEFAULT now())"))
        done = {r[0] for r in conn.execute(text("SELECT name FROM schema_migrations"))}
        supa = is_supabase(conn)
    for f in sorted(d.glob("*.sql")):
        if f.name in done:
            continue
        sql = f.read_text(encoding="utf-8")
        if sql.lstrip().startswith("-- supabase-only") and not supa:
            log.info("Skipping %s (Supabase only)", f.name)
        else:
            raw = engine.raw_connection()
            try:
                cur = raw.cursor()
                cur.execute(sql)
                raw.commit()
            finally:
                raw.close()
            log.info("Applied %s", f.name)
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO schema_migrations (name) VALUES (:n)"), {"n": f.name})
        applied.append(f.name)
    return applied
