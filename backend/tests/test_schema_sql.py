import os
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))


def test_migration_matches_models():
    from generate_schema_sql import TARGET, render
    assert TARGET.read_text(encoding="utf-8") == render(), "Run: python backend/scripts/generate_schema_sql.py"


@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL", "").startswith("postgresql"), reason="PostgreSQL only")
def test_migrations_apply_cleanly_on_postgres():
    eng = create_engine(os.environ["TEST_DATABASE_URL"])
    with eng.begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS migration_check CASCADE; CREATE SCHEMA migration_check"))
    try:
        for f in sorted((ROOT / "backend" / "migrations").glob("*.sql")):
            sql = f.read_text().replace("SET search_path = public", "SET search_path = migration_check")
            raw = eng.raw_connection()
            try:
                cur = raw.cursor()
                cur.execute("SET search_path = migration_check")
                cur.execute(sql)
                raw.commit()
            finally:
                raw.close()
        with eng.connect() as conn:
            n = conn.execute(text("SELECT count(*) FROM pg_tables WHERE schemaname='migration_check' AND rowsecurity")).scalar()
            assert n == 21
    finally:
        with eng.begin() as conn:
            conn.execute(text("DROP SCHEMA IF EXISTS migration_check CASCADE"))


def test_attribution_window_fits_meta_settings():
    # Meta exports "7-day click, 1-day view or 1-day engaged view" (46 chars)
    from app.models import AdPerformance
    assert AdPerformance.__table__.c.attribution_window.type.length >= 100
