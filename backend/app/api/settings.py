"""Settings: business rules, campaign → channel rules, performance targets, Google Sheets, users, audit, retention."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..auth import ROLES, CurrentUser, audit, get_current_user, require
from ..db import SessionLocal, get_db
from ..models import AppUser, AuditLog, CampaignChannelRule, PerformanceTarget, UploadBatch
from ..platforms import AD_PLATFORMS, SALES_CHANNELS
from ..settings_store import DEFAULTS, all_settings, set_setting
from ..sheets.sync import run_sync, sync_status
from ..storage import get_storage

router = APIRouter(prefix="/api", tags=["settings"])


@router.get("/me")
def me(user: CurrentUser = Depends(get_current_user)):
    return {"id": str(user.id), "email": user.email, "role": user.role, "full_name": user.full_name, "permissions": user.permissions}


@router.get("/settings")
def get_settings_(db: Session = Depends(get_db), _: CurrentUser = Depends(require("view_overview"))):
    return all_settings(db)


@router.put("/settings/{key}")
def put_setting(key: str, value: dict, request: Request, db: Session = Depends(get_db), user: CurrentUser = Depends(require("manage_settings"))):
    if key not in DEFAULTS:
        raise HTTPException(404, "Unknown setting")
    set_setting(db, key, value, user.email)
    audit(db, user, "setting_update", "setting", key, value, request)
    return all_settings(db)[key]


# --------------------------------------------------------------------------- channel rules
class RuleIn(BaseModel):
    ad_platform: str
    match_type: str
    pattern: str = ""
    sales_channel: str
    priority: int = 100
    is_active: bool = True


def _rule(r: CampaignChannelRule) -> dict:
    return {"id": r.id, "ad_platform": r.ad_platform, "match_type": r.match_type, "pattern": r.pattern, "sales_channel": r.sales_channel,
            "priority": r.priority, "is_active": r.is_active}


@router.get("/channel-rules")
def list_rules(db: Session = Depends(get_db), _: CurrentUser = Depends(require("view_overview"))):
    return {"items": [_rule(r) for r in db.scalars(select(CampaignChannelRule).order_by(CampaignChannelRule.priority, CampaignChannelRule.id))],
            "match_types": ["campaign_id", "name_contains", "name_regex", "account_id", "all"],
            "sales_channels": SALES_CHANNELS, "ad_platforms": AD_PLATFORMS}


def _validate_rule(body: RuleIn):
    if body.match_type not in ("campaign_id", "name_contains", "name_regex", "account_id", "all"):
        raise HTTPException(400, "Invalid match type")
    if body.sales_channel not in SALES_CHANNELS:
        raise HTTPException(400, "Invalid sales channel")
    if body.ad_platform not in AD_PLATFORMS:
        raise HTTPException(400, "Invalid ad platform")
    if body.match_type == "name_regex":
        import re
        try:
            re.compile(body.pattern)
        except re.error as exc:
            raise HTTPException(400, f"Invalid regular expression: {exc}") from exc


@router.post("/channel-rules")
def create_rule(body: RuleIn, request: Request, db: Session = Depends(get_db), user: CurrentUser = Depends(require("manage_settings"))):
    _validate_rule(body)
    r = CampaignChannelRule(**body.model_dump())
    db.add(r)
    db.commit()
    audit(db, user, "channel_rule_create", "channel_rule", str(r.id), body.model_dump(), request)
    return _rule(r)


@router.put("/channel-rules/{rule_id}")
def update_rule(rule_id: int, body: RuleIn, request: Request, db: Session = Depends(get_db), user: CurrentUser = Depends(require("manage_settings"))):
    _validate_rule(body)
    r = db.get(CampaignChannelRule, rule_id)
    if not r:
        raise HTTPException(404, "Rule not found")
    for k, v in body.model_dump().items():
        setattr(r, k, v)
    db.commit()
    audit(db, user, "channel_rule_update", "channel_rule", str(r.id), body.model_dump(), request)
    return _rule(r)


@router.delete("/channel-rules/{rule_id}")
def delete_rule(rule_id: int, request: Request, db: Session = Depends(get_db), user: CurrentUser = Depends(require("manage_settings"))):
    r = db.get(CampaignChannelRule, rule_id)
    if r:
        db.delete(r)
        db.commit()
        audit(db, user, "channel_rule_delete", "channel_rule", str(rule_id), None, request)
    return {"deleted": bool(r)}


# --------------------------------------------------------------------------- performance targets
TARGET_FIELDS = ["target_roas", "max_acos", "min_ctr", "min_cvr", "max_cpc", "min_spend_for_evaluation", "roas_decline_pct",
                 "cpc_increase_pct", "scale_roas_multiplier"]


@router.get("/performance-targets")
def list_targets(db: Session = Depends(get_db), _: CurrentUser = Depends(require("view_advertising"))):
    rows = {t.ad_platform: t for t in db.scalars(select(PerformanceTarget))}
    return {"items": [{"ad_platform": k, "label": v, **{f: getattr(rows[k], f) if k in rows else None for f in TARGET_FIELDS}}
                      for k, v in AD_PLATFORMS.items()], "fields": TARGET_FIELDS}


@router.put("/performance-targets/{ad_platform}")
def put_target(ad_platform: str, body: dict, request: Request, db: Session = Depends(get_db), user: CurrentUser = Depends(require("manage_settings"))):
    if ad_platform not in AD_PLATFORMS:
        raise HTTPException(404, "Unknown ad platform")
    t = db.scalar(select(PerformanceTarget).where(PerformanceTarget.ad_platform == ad_platform))
    if t is None:
        t = PerformanceTarget(ad_platform=ad_platform)
        db.add(t)
    for f in TARGET_FIELDS:
        if f in body:
            v = body[f]
            setattr(t, f, None if v in (None, "") else float(v))
    db.commit()
    audit(db, user, "performance_target_update", "performance_target", ad_platform, body, request)
    return {"ad_platform": ad_platform, **{f: getattr(t, f) for f in TARGET_FIELDS}}


# --------------------------------------------------------------------------- Google Sheets
@router.get("/sheets/status")
def sheets_status(db: Session = Depends(get_db), _: CurrentUser = Depends(require("view_overview"))):
    from ..config import get_settings
    st = sync_status(db)
    s = get_settings()
    email = None
    if st["configured"]:
        try:
            import json
            if s.google_service_account_json:
                email = json.loads(s.google_service_account_json).get("client_email")
            elif s.google_service_account_file:
                email = json.load(open(s.google_service_account_file)).get("client_email")
        except Exception:
            email = None
    return {**st, "service_account_email": email}


class SheetsConfig(BaseModel):
    spreadsheet_id: str | None = None
    auto_sync: bool = True


@router.put("/sheets/config")
def sheets_config(body: SheetsConfig, request: Request, db: Session = Depends(get_db), user: CurrentUser = Depends(require("manage_settings"))):
    sid = body.spreadsheet_id
    if sid and "/d/" in sid:  # accept a full spreadsheet URL
        sid = sid.split("/d/", 1)[1].split("/", 1)[0]
    set_setting(db, "sheets", {"spreadsheet_id": sid, "auto_sync": body.auto_sync}, user.email)
    audit(db, user, "sheets_config", "setting", "sheets", {"spreadsheet_id": sid}, request)
    return sync_status(db)


@router.post("/sheets/sync")
def sheets_sync(background: BackgroundTasks, retry: bool = False, wait: bool = False, db: Session = Depends(get_db),
                user: CurrentUser = Depends(require("sheets_sync"))):
    import os
    if wait or os.environ.get("VERCEL"):  # serverless: run before answering
        run = run_sync(db, "retry" if retry else "manual")
        return sync_status(db) | {"run_status": run.status}

    def _run():
        with SessionLocal() as s:
            run_sync(s, "retry" if retry else "manual")
    background.add_task(_run)
    return {"scheduled": True}


# --------------------------------------------------------------------------- users & audit
@router.get("/users")
def list_users(db: Session = Depends(get_db), _: CurrentUser = Depends(require("manage_users"))):
    return {"items": [{"id": str(u.id), "email": u.email, "full_name": u.full_name, "role": u.role, "is_active": u.is_active,
                       "last_seen_at": u.last_seen_at, "created_at": u.created_at} for u in db.scalars(select(AppUser).order_by(AppUser.email))],
            "roles": ROLES}


class UserUpdate(BaseModel):
    role: str | None = None
    is_active: bool | None = None


@router.put("/users/{user_id}")
def update_user(user_id: str, body: UserUpdate, request: Request, db: Session = Depends(get_db), user: CurrentUser = Depends(require("manage_users"))):
    u = db.get(AppUser, uuid.UUID(user_id))
    if not u:
        raise HTTPException(404, "User not found")
    if body.role:
        if body.role not in ROLES:
            raise HTTPException(400, "Invalid role")
        if u.id == user.id and body.role != "admin":
            raise HTTPException(400, "You cannot remove your own administrator role")
        u.role = body.role
    if body.is_active is not None:
        if u.id == user.id and not body.is_active:
            raise HTTPException(400, "You cannot disable your own account")
        u.is_active = body.is_active
    db.commit()
    audit(db, user, "user_update", "user", user_id, body.model_dump(), request)
    return {"id": str(u.id), "email": u.email, "role": u.role, "is_active": u.is_active}


@router.get("/audit-logs")
def audit_logs(limit: int = 200, db: Session = Depends(get_db), _: CurrentUser = Depends(require("manage_users"))):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(min(limit, 1000)))
    return {"items": [{"id": a.id, "user_email": a.user_email, "action": a.action, "entity": a.entity, "entity_id": a.entity_id,
                       "details": a.details, "ip_address": a.ip_address, "created_at": a.created_at} for a in rows]}


class RetentionBody(BaseModel):
    raw_file_days: int


@router.post("/admin/purge-raw-files")
def purge_raw_files(body: RetentionBody, request: Request, db: Session = Depends(get_db), user: CurrentUser = Depends(require("manage_settings"))):
    """Delete stored original files older than N days. Processed data and import history are kept;
    purged imports can no longer be re-previewed."""
    if body.raw_file_days < 30:
        raise HTTPException(400, "Minimum retention is 30 days")
    cutoff = datetime.now(timezone.utc) - timedelta(days=body.raw_file_days)
    storage = get_storage()
    removed = 0
    for b in db.scalars(select(UploadBatch).where(UploadBatch.created_at < cutoff, UploadBatch.storage_path.is_not(None))):
        for path in {b.storage_path, *[i.storage_path for i in b.imports if i.storage_path]}:
            try:
                storage.delete(path)
                removed += 1
            except Exception:
                pass
        b.storage_path = None
        for i in b.imports:
            i.storage_path = None
    db.commit()
    audit(db, user, "purge_raw_files", "storage", None, {"older_than_days": body.raw_file_days, "files": removed}, request)
    return {"removed_files": removed}


@router.post("/admin/purge-audit-logs")
def purge_audit(body: RetentionBody, request: Request, db: Session = Depends(get_db), user: CurrentUser = Depends(require("manage_settings"))):
    if body.raw_file_days < 90:
        raise HTTPException(400, "Minimum audit retention is 90 days")
    cutoff = datetime.now(timezone.utc) - timedelta(days=body.raw_file_days)
    n = db.execute(delete(AuditLog).where(AuditLog.created_at < cutoff)).rowcount
    db.commit()
    audit(db, user, "purge_audit_logs", "audit_log", None, {"older_than_days": body.raw_file_days, "deleted": n}, request)
    return {"deleted": n}


