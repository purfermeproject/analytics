"""FastAPI application entry point."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from . import models  # noqa: F401 - register tables
from .api import ad_spend, analytics, exports, imports, products, settings, templates
from .config import get_settings
from .db import Base, SessionLocal, get_engine
from .ingestion.registry import seed_templates
from .models import PerformanceTarget
from .platforms import AD_PLATFORMS

log = logging.getLogger("purferme")


def bootstrap() -> None:
    s = get_settings()
    engine = get_engine()
    if s.auto_create_tables:
        Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed_templates(db)
        existing = set(db.scalars(select(PerformanceTarget.ad_platform)))
        for k in AD_PLATFORMS:
            if k not in existing:
                db.add(PerformanceTarget(ad_platform=k))  # all thresholds empty: no universal targets
        db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    bootstrap()
    yield


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title=s.app_name, version="1.0.0", lifespan=lifespan,
                  docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_origin_list, allow_credentials=True,
                       allow_methods=["*"], allow_headers=["*"], expose_headers=["Content-Disposition"])
    for r in (analytics, ad_spend, imports, products, templates, settings, exports):
        app.include_router(r.router)

    @app.get("/api/health")
    def health():
        return {"status": "ok", "auth_mode": s.auth_mode, "storage": s.storage_backend}

    return app


app = create_app()
