"""FastAPI application entry point."""
from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool
from sqlalchemy import select

from . import models  # noqa: F401 - register tables
from .api import ad_spend, analytics, exports, imports, login, products, settings, templates
from .config import get_settings
from .db import Base, SessionLocal, get_engine
from .ingestion.registry import seed_templates
from .models import PerformanceTarget
from .platforms import AD_PLATFORMS

log = logging.getLogger("purferme")


_booted = False
_boot_lock = threading.Lock()


def ensure_bootstrapped() -> None:
    """Run bootstrap once per process (serverless platforms may skip ASGI lifespan events)."""
    global _booted
    if _booted:
        return
    with _boot_lock:
        if not _booted:
            bootstrap()
            _booted = True


def add_missing_sqlite_columns(engine) -> list[str]:
    """create_all never alters existing tables; add columns introduced by newer versions (keeps all data)."""
    from sqlalchemy import inspect, text

    added = []
    insp = inspect(engine)
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have or col.primary_key:
                    continue
                ddl = f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {col.type.compile(engine.dialect)}'
                conn.execute(text(ddl))
                added.append(f"{table.name}.{col.name}")
                log.info("added column %s.%s", table.name, col.name)
    return added


def bootstrap() -> None:
    s = get_settings()
    engine = get_engine()
    if s.run_migrations:
        from .migrate import run_migrations
        for name in run_migrations(engine):
            log.info("migration applied: %s", name)
    if s.auto_create_tables:
        Base.metadata.create_all(engine)
        if engine.dialect.name == "sqlite":
            add_missing_sqlite_columns(engine)
    with SessionLocal() as db:
        seed_templates(db)
        if s.auth_mode == "local" and s.admin_email and s.admin_password:
            import uuid as _uuid

            from sqlalchemy import func

            from .models import AppUser
            from .passwords import hash_password
            email = s.admin_email.strip().lower()
            u = db.scalar(select(AppUser).where(func.lower(AppUser.email) == email))
            if u is None:
                db.add(AppUser(id=_uuid.uuid4(), email=email, full_name="Administrator", role="admin",
                               password_hash=hash_password(s.admin_password)))
            elif not u.password_hash:
                u.password_hash, u.role = hash_password(s.admin_password), "admin"
        existing = set(db.scalars(select(PerformanceTarget.ad_platform)))
        for k in AD_PLATFORMS:
            if k not in existing:
                db.add(PerformanceTarget(ad_platform=k))  # all thresholds empty: no universal targets
        db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _booted
    bootstrap()
    _booted = True
    yield


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title=s.app_name, version="1.0.0", lifespan=lifespan,
                  docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_origin_list, allow_credentials=True,
                       allow_methods=["*"], allow_headers=["*"], expose_headers=["Content-Disposition"])
    @app.middleware("http")
    async def _boot(request, call_next):
        try:
            if not _booted:
                await run_in_threadpool(ensure_bootstrapped)
            return await call_next(request)
        except Exception as exc:  # return a readable error the browser can show (with CORS headers)
            log.exception("Unhandled error on %s", request.url.path)
            from fastapi.responses import JSONResponse
            resp = JSONResponse({"detail": f"Server error: {type(exc).__name__}: {str(exc).splitlines()[0][:300]}"},
                                status_code=500)
            origin = request.headers.get("origin")
            if origin and (origin in s.cors_origin_list or "*" in s.cors_origin_list):
                resp.headers["Access-Control-Allow-Origin"] = origin
                resp.headers["Access-Control-Allow-Credentials"] = "true"
                resp.headers["Vary"] = "Origin"
            return resp

    for r in (login, analytics, ad_spend, imports, products, templates, settings, exports):
        app.include_router(r.router)

    @app.get("/api/health")
    def health():
        return {"status": "ok", "auth_mode": s.auth_mode, "storage": s.storage_backend}

    return app


app = create_app()
