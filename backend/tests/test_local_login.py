"""Built-in login (AUTH_MODE=local) and file storage inside the database."""
import pytest

from app import samples, storage
from app.config import get_settings


@pytest.fixture()
def local(monkeypatch, engine):
    s = get_settings()
    for k, v in {"auth_mode": "local", "app_secret_key": "x" * 40, "admin_email": "Owner@PurFerme.example",
                 "admin_password": "StartPass123"}.items():
        monkeypatch.setattr(s, k, v)
    storage.set_storage(storage.DatabaseStorage())
    from fastapi.testclient import TestClient

    from app.main import create_app
    with TestClient(create_app()) as c:
        yield c
    storage.set_storage(None)


def h(t):
    return {"Authorization": f"Bearer {t}"}


def test_login_roles_passwords_and_db_storage(local):
    c = local
    assert c.get("/api/auth/config").json()["mode"] == "local"
    assert c.get("/api/me").status_code == 401
    assert c.post("/api/auth/login", json={"email": "owner@purferme.example", "password": "wrong"}).status_code == 401
    tok = c.post("/api/auth/login", json={"email": "OWNER@purferme.example", "password": "StartPass123"}).json()["token"]
    assert c.get("/api/me", headers=h(tok)).json()["role"] == "admin"
    # upload stores the original file inside PostgreSQL (stored_files)
    up = c.post("/api/uploads", headers=h(tok), files=[("files", ("SAMPLE_Meta.zip", samples.meta_zip(), "application/zip"))],
                data={"auto_commit": "true"}).json()["uploads"][0]
    assert up["imports"][0]["status"] == "committed"
    orig = c.get(f"/api/uploads/{up['batch_id']}/original", headers=h(tok))
    assert orig.status_code == 200 and orig.content[:2] == b"PK"
    assert c.post("/api/imports/reprocess", headers=h(tok), json={}).json()["results"][0]["status"] == "committed"
    # admin adds a colleague with a temporary password
    new = c.post("/api/users", headers=h(tok), json={"email": "Viewer@purferme.example", "role": "management"}).json()
    assert c.post("/api/users", headers=h(tok), json={"email": "viewer@purferme.example"}).status_code == 409
    vt = c.post("/api/auth/login", json={"email": "viewer@purferme.example", "password": new["temporary_password"]}).json()["token"]
    assert c.get("/api/ad-spend", headers=h(vt)).status_code == 200
    assert c.post("/api/recharges", headers=h(vt), json={"recharge_date": "2026-10-01", "ad_platform": "meta_ads", "amount": 5}).status_code == 403
    assert c.post("/api/auth/change-password", headers=h(vt), json={"current_password": new["temporary_password"], "new_password": "weak"}).status_code == 400
    assert c.post("/api/auth/change-password", headers=h(vt), json={"current_password": new["temporary_password"], "new_password": "Better-Pass-2026"}).status_code == 200
    assert c.post("/api/auth/login", json={"email": "viewer@purferme.example", "password": "Better-Pass-2026"}).status_code == 200
    # disabling a user locks them out immediately
    c.put(f"/api/users/{new['id']}", headers=h(tok), json={"is_active": False})
    assert c.get("/api/me", headers=h(vt)).status_code == 401
    assert c.get("/api/me", headers=h("not-a-token")).status_code == 401


def test_password_hashing():
    from app.passwords import hash_password, verify_password
    hsh = hash_password("Secret-123x")
    assert hsh.startswith("scrypt$") and verify_password("Secret-123x", hsh) and not verify_password("Secret-123y", hsh)
    assert not verify_password("x", None)


def test_old_sqlite_database_gets_new_columns(tmp_path):
    import sqlite3
    from sqlalchemy import create_engine, inspect
    from app.db import Base
    from app.main import add_missing_sqlite_columns
    url = f"sqlite:///{tmp_path / 'old.db'}"
    eng = create_engine(url)
    Base.metadata.create_all(eng)
    eng.dispose()
    con = sqlite3.connect(tmp_path / "old.db")
    con.execute("INSERT INTO app_users (id, email, role, is_active, created_at, updated_at) "
                "VALUES ('x', 'a@b.c', 'admin', 1, '2026-01-01', '2026-01-01')")
    con.execute("ALTER TABLE app_users DROP COLUMN password_hash")
    con.commit(); con.close()
    eng = create_engine(url)
    assert "app_users.password_hash" in add_missing_sqlite_columns(eng)
    assert "password_hash" in {c["name"] for c in inspect(eng).get_columns("app_users")}
    with eng.connect() as c:
        assert c.exec_driver_sql("SELECT email FROM app_users").scalar() == "a@b.c"
