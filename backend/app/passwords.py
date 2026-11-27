"""Password hashing (scrypt, standard library) and login tokens for the built-in login."""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import uuid
from datetime import datetime, timedelta, timezone

import jwt

from .config import get_settings

_N, _R, _P = 2 ** 14, 8, 1


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt${_N}${_R}${_P}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored or not stored.startswith("scrypt$"):
        return False
    try:
        _, n, r, p, salt, dk = stored.split("$")
        got = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(got, base64.b64decode(dk))
    except (ValueError, TypeError):
        return False


def password_problem(password: str) -> str | None:
    if len(password) < 10:
        return "Password must be at least 10 characters"
    if password.lower() == password or password.upper() == password or not any(c.isdigit() for c in password):
        return "Use upper- and lower-case letters and at least one number"
    return None


def _secret() -> str:
    s = get_settings().app_secret_key
    if not s or len(s) < 32:
        raise RuntimeError("APP_SECRET_KEY (at least 32 characters) is required for AUTH_MODE=local")
    return s


def issue_token(user_id: uuid.UUID, email: str) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": str(user_id), "email": email, "iat": now, "aud": "purferme-analytics",
                       "exp": now + timedelta(days=get_settings().login_token_days)}, _secret(), algorithm="HS256")


def read_token(token: str) -> dict:
    return jwt.decode(token, _secret(), algorithms=["HS256"], audience="purferme-analytics")
