"""Application configuration loaded from environment variables.

All credentials are read from the environment (or a local ``.env`` file in
development). Nothing secret is ever sent to the frontend.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Pur' Ferme Analytics"
    environment: str = Field("development", description="development | test | production")

    # Database. Supabase: postgresql+psycopg://postgres:<pw>@db.<ref>.supabase.co:5432/postgres
    database_url: str = f"sqlite:///{BACKEND_DIR / 'data' / 'purferme.db'}"
    # Create tables from the ORM metadata on startup (dev/SQLite only; use migrations on Postgres).
    auto_create_tables: bool = True

    # Authentication: "supabase" verifies Supabase JWTs; "dev" trusts a fixed local admin user.
    auth_mode: str = "dev"
    supabase_url: str | None = None
    supabase_jwt_secret: str | None = None  # legacy HS256 secret; JWKS is used when absent
    supabase_service_role_key: str | None = None
    admin_emails: str = ""  # comma-separated emails bootstrapped as administrators

    # Storage for original uploaded reports: "local" or "supabase"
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

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def admin_email_list(self) -> list[str]:
        return [e.strip().lower() for e in self.admin_emails.split(",") if e.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
