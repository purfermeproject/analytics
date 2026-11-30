"""Authentication (Supabase JWT) and role-based access control.

Roles
-----
admin       full access: configuration, imports, users, analytics
marketing   advertising & campaign analytics, uploads
operations  sales, product & inventory analytics, uploads, product master
management  read-only access to dashboards and reports

The permission matrix below is the single place to adjust access.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache

import jwt
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import AppUser, AuditLog

ROLES = ["admin", "marketing", "operations", "management"]
ALL = set(ROLES)

PERMISSIONS: dict[str, set[str]] = {
    "view_overview": ALL,
    "view_sales": {"admin", "operations", "management"},
    "view_advertising": {"admin", "marketing", "management"},
    "view_platforms": ALL,
    "view_products": {"admin", "operations", "marketing", "management"},
    "view_profitability": {"admin", "management"},
    "view_inventory": {"admin", "operations", "management"},
    "view_growth": ALL,
    "view_imports": {"admin", "marketing", "operations"},
    "upload": {"admin", "marketing", "operations"},
    "commit_import": {"admin", "marketing", "operations"},
    "rollback_import": {"admin"},
    "manage_products": {"admin", "operations"},
    "manage_mappings": {"admin"},
    "manage_settings": {"admin"},
    "manage_users": {"admin"},
    "export": ALL,
    "sheets_sync": {"admin", "marketing", "operations"},
    "manage_recharges": {"admin", "marketing"},
    "manage_events": {"admin", "marketing"},
}

DEV_USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")


@dataclass
class CurrentUser:
    id: uuid.UUID
    email: str
    role: str
    full_name: str | None = None

    def can(self, permission: str) -> bool:
        return self.role in PERMISSIONS.get(permission, set())

    @property
    def permissions(self) -> list[str]:
        return sorted(p for p in PERMISSIONS if self.can(p))


@lru_cache
def _jwks_client(url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(url, cache_keys=True)


def verify_supabase_token(token: str) -> dict:
    s = get_settings()
    try:
        if s.supabase_jwt_secret:
            return jwt.decode(token, s.supabase_jwt_secret, algorithms=["HS256"], audience="authenticated")
        if not s.supabase_url:
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "SUPABASE_URL or SUPABASE_JWT_SECRET must be configured")
        key = _jwks_client(s.supabase_url.rstrip("/") + "/auth/v1/.well-known/jwks.json").get_signing_key_from_jwt(token)
        return jwt.decode(token, key.key, algorithms=["RS256", "ES256"], audience="authenticated")
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, f"Invalid or expired session: {exc}") from exc


def _find(db: Session, uid: uuid.UUID, email: str) -> AppUser | None:
    return db.get(AppUser, uid) or db.scalar(select(AppUser).where(AppUser.email == email))


def _upsert_user(db: Session, uid: uuid.UUID, email: str, name: str | None, default_role: str) -> AppUser:
    user = _find(db, uid, email)
    if user is None:
        try:
            user = AppUser(id=uid, email=email, full_name=name, role=default_role)
            db.add(user)
            db.commit()
        except IntegrityError:  # concurrent first requests of the same user
            db.rollback()
            user = _find(db, uid, email)
    now = datetime.now(timezone.utc)
    seen = user.last_seen_at
    if seen is not None and seen.tzinfo is None:
        seen = seen.replace(tzinfo=timezone.utc)
    if seen is None or now - seen > timedelta(minutes=5):  # throttle activity writes
        user.last_seen_at = now
        db.commit()
    return user


def get_current_user(request: Request, db: Session = Depends(get_db)) -> CurrentUser:
    s = get_settings()
    if s.auth_mode == "dev":
        if s.environment == "production":
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "AUTH_MODE=dev is not allowed in production")
        user = _upsert_user(db, DEV_USER_ID, "dev@localhost", "Local Developer", "admin")
        return CurrentUser(user.id, user.email, user.role, user.full_name)
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    if s.auth_mode == "local":
        from .passwords import read_token
        try:
            claims = read_token(header.split(" ", 1)[1])
        except jwt.PyJWTError as exc:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired — please sign in again") from exc
        user = db.get(AppUser, uuid.UUID(claims["sub"]))
        if user is None or not user.is_active or not user.password_hash:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account not found or disabled")
        _upsert_user(db, user.id, user.email, user.full_name, user.role)  # updates last-seen
        return CurrentUser(user.id, user.email, user.role, user.full_name)
    claims = verify_supabase_token(header.split(" ", 1)[1])
    email = (claims.get("email") or "").lower()
    if not claims.get("sub") or not email:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token has no user")
    first_user = db.scalar(select(AppUser.id).limit(1)) is None
    default_role = "admin" if (email in s.admin_email_list or (first_user and not s.admin_email_list)) else "management"
    user = _upsert_user(db, uuid.UUID(claims["sub"]), email, (claims.get("user_metadata") or {}).get("full_name"), default_role)
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your account is disabled. Contact an administrator.")
    return CurrentUser(user.id, user.email, user.role, user.full_name)


def require(permission: str):
    def dep(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if not user.can(permission):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Your role ({user.role}) does not have access to this feature")
        return user
    return dep


def audit(db: Session, user: CurrentUser | None, action: str, entity: str | None = None, entity_id: str | None = None,
          details: dict | None = None, request: Request | None = None) -> None:
    db.add(AuditLog(user_id=user.id if user else None, user_email=user.email if user else None, action=action, entity=entity,
                    entity_id=entity_id, details=details, ip_address=(request.client.host if request and request.client else None)))
    db.commit()
