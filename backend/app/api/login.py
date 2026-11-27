"""Built-in login (AUTH_MODE=local): sign in, change password, admin user management."""
from __future__ import annotations

import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import ROLES, CurrentUser, audit, get_current_user, require
from ..config import get_settings
from ..db import get_db
from ..models import AppUser
from ..passwords import hash_password, issue_token, password_problem, verify_password

router = APIRouter(prefix="/api", tags=["login"])


def _local():
    if get_settings().auth_mode != "local":
        raise HTTPException(404, "Built-in login is not enabled (AUTH_MODE is not 'local')")


class LoginIn(BaseModel):
    email: str
    password: str


@router.get("/auth/config")
def auth_config():
    return {"mode": get_settings().auth_mode}


@router.post("/auth/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    _local()
    user = db.scalar(select(AppUser).where(func.lower(AppUser.email) == body.email.strip().lower()))
    if user is None or not user.is_active or not verify_password(body.password, user.password_hash):
        audit(db, None, "login_failed", "user", None, {"email": body.email.strip().lower()[:320]}, request)
        raise HTTPException(401, "Wrong email or password")
    audit(db, CurrentUser(user.id, user.email, user.role), "login", "user", str(user.id), None, request)
    return {"token": issue_token(user.id, user.email), "email": user.email, "role": user.role}


class PasswordChange(BaseModel):
    current_password: str
    new_password: str


@router.post("/auth/change-password")
def change_password(body: PasswordChange, request: Request, db: Session = Depends(get_db), user: CurrentUser = Depends(get_current_user)):
    _local()
    u = db.get(AppUser, user.id)
    if not verify_password(body.current_password, u.password_hash):
        raise HTTPException(400, "Current password is wrong")
    if (p := password_problem(body.new_password)):
        raise HTTPException(400, p)
    u.password_hash = hash_password(body.new_password)
    db.commit()
    audit(db, user, "password_change", "user", str(user.id), None, request)
    return {"ok": True}


class NewUser(BaseModel):
    email: str = Field(..., min_length=3)
    full_name: str | None = None
    role: str = "management"


@router.post("/users")
def create_user(body: NewUser, request: Request, db: Session = Depends(get_db), admin: CurrentUser = Depends(require("manage_users"))):
    _local()
    email = body.email.strip().lower()
    if "@" not in email:
        raise HTTPException(400, "Enter a valid email")
    if body.role not in ROLES:
        raise HTTPException(400, "Invalid role")
    if db.scalar(select(AppUser).where(func.lower(AppUser.email) == email)):
        raise HTTPException(409, "A user with this email already exists")
    temp = secrets.token_urlsafe(9) + "A1"
    u = AppUser(id=uuid.uuid4(), email=email, full_name=body.full_name, role=body.role, password_hash=hash_password(temp))
    db.add(u)
    db.commit()
    audit(db, admin, "user_create", "user", str(u.id), {"email": email, "role": body.role}, request)
    return {"id": str(u.id), "email": email, "role": u.role, "temporary_password": temp}


@router.post("/users/{user_id}/reset-password")
def reset_password(user_id: str, request: Request, db: Session = Depends(get_db), admin: CurrentUser = Depends(require("manage_users"))):
    _local()
    u = db.get(AppUser, uuid.UUID(user_id))
    if not u:
        raise HTTPException(404, "User not found")
    temp = secrets.token_urlsafe(9) + "A1"
    u.password_hash = hash_password(temp)
    db.commit()
    audit(db, admin, "password_reset", "user", user_id, None, request)
    return {"email": u.email, "temporary_password": temp}
