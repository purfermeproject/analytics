"""Application configuration loaded from environment variables.

All credentials are read from the environment (or a local ``.env`` file in
development). Nothing secret is ever sent to the frontend.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Pur' Ferme Analytics"
    environment: str = Field("development", description="development | test | production")

    # Database. Supabase: postgresql+psycopg://postgres:<pw>@db.<ref>.supabase.co:5432/postgres
    database_url: str = ""  # empty -> POSTGRES_URL / *_DATABASE_URL from the host, else local SQLite file
    # Create tables from the ORM metadata on startup (dev/SQLite only; use migrations on Postgres).
    auto_create_tables: bool = True
    # Apply SQL migrations from backend/migrations on startup (plain PostgreSQL hosting)
    run_migrations: bool = True

    # Authentication: "local" = built-in email/password login (plain PostgreSQL hosting);
    # "supabase" verifies Supabase JWTs; "dev" trusts a fixed local admin user (never in production).
    auth_mode: str = "dev"
    app_secret_key: str | None = None  # signs login tokens in "local" mode — long random value
    login_token_days: int = 7
    admin_email: str | None = None  # "local" mode: first administrator, created on startup if missing
    admin_password: str | None = None
    supabase_url: str | None = None
    supabase_jwt_secret: str | None = None  # legacy HS256 secret; JWKS is used when absent
    supabase_service_role_key: str | None = None
    admin_emails: str = ""  # comma-separated emails bootstrapped as administrators

    # Storage for original uploaded reports: "database" (inside PostgreSQL), "local" (disk) or "supabase"
    storage_backend: str = "local"
    local_storage_dir: str = str(BACKEND_DIR / "storage")
    supabase_storage_bucket: str = "raw-reports"

    # Upload safety limits
    max_upload_bytes: int = 200 * 1024 * 1024
    max_zip_members: int = 500
    max_zip_total_uncompressed_bytes: int = 600 * 1024 * 1024
    max_zip_member_bytes: int = 150 * 1024 * 1024
    max_zip_compression_ratio: float = 150.0
    max_zip_nesting_depth: int = 2
    max_rows_per_sheet: int = 1_000_000

    # Google Sheets (service account JSON as a string or a path to the file)
    google_service_account_json: str | None = None
    google_service_account_file: str | None = None
    google_sheets_spreadsheet_id: str | None = None
    sheets_auto_sync: bool = True
    sheets_max_master_rows: int = 50_000

    # Privacy: salt used to hash customer identifiers (never store raw emails/phones)
    customer_hash_salt: str = "change-me"

    cors_origins: str = "http://localhost:3000"
    default_timezone: str = "Asia/Kolkata"
    default_currency: str = "INR"

    @field_validator("database_url", mode="before")
    @classmethod
    def _fallback(cls, v):
        """Hosting integrations name the variable differently (Vercel/Neon: POSTGRES_URL or a custom prefix)."""
        if v:
            return v
        import os
        for name in ("POSTGRES_URL", "NEON_DATABASE_URL"):
            if os.environ.get(name):
                return os.environ[name]
        for name, val in sorted(os.environ.items()):
            if val and (name.endswith("_DATABASE_URL") or name.endswith("_POSTGRES_URL")) and "UNPOOLED" not in name \
                    and val.startswith(("postgres://", "postgresql://")):
                return val
        return f"sqlite:///{BACKEND_DIR / 'data' / 'purferme.db'}"

    @field_validator("database_url")
    @classmethod
    def _driver(cls, v: str) -> str:
        """Accept provider URLs as given (postgres:// or postgresql://) and use the psycopg 3 driver."""
        v = v.strip()
        if v.startswith("psql "):  # copied as a psql command: psql 'postgresql://…'
            v = v[5:].strip()
        v = v.strip("'\"")
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix):]
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def admin_email_list(self) -> list[str]:
        return [e.strip().lower() for e in self.admin_emails.split(",") if e.strip()]


def config_problems(s: "Settings") -> list[str]:
    """Settings that would stop a hosted (serverless) deployment from working, in plain words."""
    import os
    hosted = bool(os.environ.get("VERCEL")) or s.environment == "production"
    out = []
    if hosted and s.database_url.startswith("sqlite"):
        seen = sorted(n for n in os.environ if any(k in n.upper() for k in ("DATABASE", "POSTGRES", "NEON", "PGHOST")))
        out.append("DATABASE_URL is not set for this deployment. Add it in THIS Vercel project → Settings → Environment "
                   "Variables (tick Production), then Redeploy. "
                   + (f"Database-related variable names this deployment can see: {', '.join(seen)}." if seen
                      else "This deployment sees no database-related variables at all."))
    elif hosted and not s.database_url.startswith(("postgresql", "sqlite")):
        out.append("DATABASE_URL does not look like a PostgreSQL connection string (it should start with postgresql://).")
    if hosted and s.storage_backend == "local":
        out.append("STORAGE_BACKEND must be 'database' on Vercel (the server's disk is read-only).")
    if s.auth_mode == "local" and not (s.app_secret_key and len(s.app_secret_key) >= 32):
        out.append("APP_SECRET_KEY is missing or shorter than 32 characters.")
    if hosted and s.auth_mode == "dev":
        out.append("AUTH_MODE must be 'local' (built-in login) when hosted.")
    if s.auth_mode == "local" and not s.admin_email:
        out.append("ADMIN_EMAIL is not set (your first login).")
    if s.auth_mode == "local" and not s.admin_password:
        out.append("ADMIN_PASSWORD is not set (your first password).")
    return out


@lru_cache
def get_settings() -> Settings:
    return Settings()
