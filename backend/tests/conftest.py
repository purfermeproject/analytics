"""Test fixtures. Uses SQLite by default; set TEST_DATABASE_URL to run against PostgreSQL."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="purferme-tests-")
os.environ.setdefault("AUTH_MODE", "dev")
os.environ["ENVIRONMENT"] = "test"
os.environ["LOCAL_STORAGE_DIR"] = str(Path(_TMP) / "storage")
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", f"sqlite:///{_TMP}/bootstrap.db")
os.environ["SHEETS_AUTO_SYNC"] = "false"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402

from app import storage  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db import Base, SessionLocal, init_engine  # noqa: E402


@pytest.fixture()
def engine(tmp_path):
    url = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{tmp_path}/test.db"
    eng = init_engine(url)
    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    storage.set_storage(storage.LocalStorage(str(tmp_path / "storage")))
    yield eng
    Base.metadata.drop_all(eng)
    eng.dispose()
    storage.set_storage(None)


@pytest.fixture()
def db(engine):
    from app.main import bootstrap

    bootstrap()
    s = SessionLocal()
    try:
        yield s
    finally:
        s.close()


@pytest.fixture()
def client(engine):
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app()) as c:
        yield c


@pytest.fixture()
def settings():
    return get_settings()
