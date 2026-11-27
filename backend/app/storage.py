"""Raw report storage: local filesystem (dev) or Supabase Storage (production).

Original uploads are always preserved unchanged, separately from processed
data, so any import can be re-processed or audited later.
"""
from __future__ import annotations

from pathlib import Path

import httpx

from .config import Settings, get_settings


class StorageBackend:
    def put(self, path: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        raise NotImplementedError

    def get(self, path: str) -> bytes:
        raise NotImplementedError

    def delete(self, path: str) -> None:
        raise NotImplementedError


class LocalStorage(StorageBackend):
    def __init__(self, root: str):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _full(self, path: str) -> Path:
        full = (self.root / path).resolve()
        if self.root not in full.parents and full != self.root:
            raise ValueError("Invalid storage path")
        return full

    def put(self, path: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        full = self._full(path)
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_bytes(data)
        return path

    def get(self, path: str) -> bytes:
        return self._full(path).read_bytes()

    def delete(self, path: str) -> None:
        full = self._full(path)
        if full.exists():
            full.unlink()


class SupabaseStorage(StorageBackend):
    """Uses the Supabase Storage REST API with the service-role key (server side only)."""

    def __init__(self, url: str, service_key: str, bucket: str):
        self.base = url.rstrip("/") + "/storage/v1/object"
        self.bucket = bucket
        self.headers = {"Authorization": f"Bearer {service_key}", "apikey": service_key}

    def put(self, path: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        r = httpx.post(f"{self.base}/{self.bucket}/{path}", content=data,
                       headers={**self.headers, "Content-Type": content_type, "x-upsert": "true"}, timeout=120)
        r.raise_for_status()
        return path

    def get(self, path: str) -> bytes:
        r = httpx.get(f"{self.base}/{self.bucket}/{path}", headers=self.headers, timeout=120)
        r.raise_for_status()
        return r.content

    def delete(self, path: str) -> None:
        r = httpx.request("DELETE", f"{self.base}/{self.bucket}", json={"prefixes": [path]}, headers=self.headers, timeout=60)
        r.raise_for_status()


class DatabaseStorage(StorageBackend):
    """Stores files in the stored_files table of the application database."""

    def put(self, path: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        from .db import SessionLocal
        from .models import StoredFile

        with SessionLocal() as db:
            row = db.get(StoredFile, path)
            if row is None:
                db.add(StoredFile(path=path, data=data, content_type=content_type, size=len(data)))
            else:
                row.data, row.content_type, row.size = data, content_type, len(data)
            db.commit()
        return path

    def get(self, path: str) -> bytes:
        from .db import SessionLocal
        from .models import StoredFile

        with SessionLocal() as db:
            row = db.get(StoredFile, path)
            if row is None:
                raise FileNotFoundError(path)
            return bytes(row.data)

    def delete(self, path: str) -> None:
        from .db import SessionLocal
        from .models import StoredFile

        with SessionLocal() as db:
            row = db.get(StoredFile, path)
            if row is not None:
                db.delete(row)
                db.commit()


_storage: StorageBackend | None = None


def get_storage(settings: Settings | None = None) -> StorageBackend:
    global _storage
    if _storage is None:
        s = settings or get_settings()
        if s.storage_backend == "database":
            _storage = DatabaseStorage()
        elif s.storage_backend == "supabase":
            if not (s.supabase_url and s.supabase_service_role_key):
                raise RuntimeError("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required for Supabase storage")
            _storage = SupabaseStorage(s.supabase_url, s.supabase_service_role_key, s.supabase_storage_bucket)
        else:
            _storage = LocalStorage(s.local_storage_dir)
    return _storage


def set_storage(storage: StorageBackend | None) -> None:
    global _storage
    _storage = storage
