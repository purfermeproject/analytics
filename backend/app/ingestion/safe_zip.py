"""Safe extraction of uploaded archives and report files.

Protections
-----------
* ZIP bombs: limits on member count, per-member and total *actual* bytes read
  (header sizes are not trusted — data is streamed and counted), and on the
  compression ratio of each member.
* Path traversal: absolute paths, drive letters and ``..`` components are
  rejected; files are never written to disk using archive paths.
* Symlinks and encrypted members are rejected.
* Nested ZIPs are followed up to ``max_zip_nesting_depth``.
* Only report extensions (csv, tsv, txt, xlsx, xls) are processed; anything
  else is reported as ignored, never executed.
* XLSX files (themselves ZIPs) are checked for bombs before parsing.
"""
from __future__ import annotations

import hashlib
import io
import stat
import zipfile
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from ..config import Settings, get_settings

REPORT_EXTENSIONS = {".csv", ".tsv", ".txt", ".xlsx", ".xls"}
IGNORED_PREFIXES = ("__MACOSX/",)
CHUNK = 1024 * 64


class UnsafeArchiveError(Exception):
    """Raised when an upload violates a safety limit."""


@dataclass
class ExtractedFile:
    archive_path: str  # path inside the upload (e.g. "Amazon_Oct.zip/Reports/Business.csv")
    filename: str
    data: bytes
    checksum: str

    @property
    def size(self) -> int:
        return len(self.data)

    @property
    def extension(self) -> str:
        return PurePosixPath(self.filename).suffix.lower()


@dataclass
class ExtractionResult:
    files: list[ExtractedFile] = field(default_factory=list)
    ignored: list[dict] = field(default_factory=list)  # {"path":..., "reason":...}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _safe_member_name(name: str) -> str:
    norm = name.replace("\\", "/")
    if norm.startswith("/") or (len(norm) > 1 and norm[1] == ":"):
        raise UnsafeArchiveError(f"Absolute path in archive: {name!r}")
    parts = [p for p in norm.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise UnsafeArchiveError(f"Path traversal attempt in archive: {name!r}")
    return "/".join(parts)


def _read_member(zf: zipfile.ZipFile, info: zipfile.ZipInfo, budget: list[int], s: Settings) -> bytes:
    if info.flag_bits & 0x1:
        raise UnsafeArchiveError(f"Encrypted archive member not supported: {info.filename!r}")
    mode = (info.external_attr >> 16) & 0xFFFF
    if mode and stat.S_ISLNK(mode):
        raise UnsafeArchiveError(f"Symbolic link in archive: {info.filename!r}")
    if info.file_size > s.max_zip_member_bytes:
        raise UnsafeArchiveError(f"Archive member too large: {info.filename!r}")
    if info.compress_size and info.file_size / max(info.compress_size, 1) > s.max_zip_compression_ratio:
        raise UnsafeArchiveError(f"Suspicious compression ratio (possible ZIP bomb): {info.filename!r}")
    out = io.BytesIO()
    read = 0
    with zf.open(info) as fh:
        while True:
            chunk = fh.read(CHUNK)
            if not chunk:
                break
            read += len(chunk)
            budget[0] -= len(chunk)
            if read > s.max_zip_member_bytes:
                raise UnsafeArchiveError(f"Archive member exceeds size limit: {info.filename!r}")
            if budget[0] < 0:
                raise UnsafeArchiveError("Archive exceeds the total uncompressed size limit (possible ZIP bomb)")
            out.write(chunk)
    data = out.getvalue()
    if info.compress_size and len(data) / max(info.compress_size, 1) > s.max_zip_compression_ratio:
        raise UnsafeArchiveError(f"Suspicious compression ratio (possible ZIP bomb): {info.filename!r}")
    return data


def _extract_zip(data: bytes, prefix: str, depth: int, result: ExtractionResult, budget: list[int], counter: list[int], s: Settings) -> None:
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise UnsafeArchiveError(f"{prefix or 'upload'}: not a valid ZIP archive") from exc
    with zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            counter[0] += 1
            if counter[0] > s.max_zip_members:
                raise UnsafeArchiveError(f"Archive contains more than {s.max_zip_members} files")
            name = _safe_member_name(info.filename)
            full = f"{prefix}/{name}" if prefix else name
            base = PurePosixPath(name).name
            if name.startswith(IGNORED_PREFIXES) or base.startswith((".", "~$")):
                result.ignored.append({"path": full, "reason": "System or temporary file"})
                continue
            ext = PurePosixPath(base).suffix.lower()
            if ext == ".zip":
                if depth + 1 > s.max_zip_nesting_depth:
                    raise UnsafeArchiveError(f"ZIP nesting deeper than {s.max_zip_nesting_depth} levels: {full!r}")
                inner = _read_member(zf, info, budget, s)
                _extract_zip(inner, full, depth + 1, result, budget, counter, s)
                continue
            if ext not in REPORT_EXTENSIONS:
                result.ignored.append({"path": full, "reason": f"Unsupported file type '{ext or 'none'}'"})
                continue
            payload = _read_member(zf, info, budget, s)
            result.files.append(ExtractedFile(full, base, payload, sha256(payload)))


def extract_upload(filename: str, data: bytes, settings: Settings | None = None) -> ExtractionResult:
    """Return report files from an uploaded ZIP / CSV / XLS(X)."""
    s = settings or get_settings()
    if len(data) > s.max_upload_bytes:
        raise UnsafeArchiveError(f"Upload exceeds {s.max_upload_bytes // (1024 * 1024)} MB limit")
    safe_name = PurePosixPath(filename.replace("\\", "/")).name or "upload"
    ext = PurePosixPath(safe_name).suffix.lower()
    result = ExtractionResult()
    if ext == ".zip":
        _extract_zip(data, safe_name, 1, result, [s.max_zip_total_uncompressed_bytes], [0], s)
    elif ext in REPORT_EXTENSIONS:
        result.files.append(ExtractedFile(safe_name, safe_name, data, sha256(data)))
    else:
        raise UnsafeArchiveError(f"Unsupported file type '{ext}'. Upload ZIP, CSV, XLS or XLSX files.")
    return result


def check_xlsx_container(data: bytes, settings: Settings | None = None) -> None:
    """XLSX is a ZIP; reject spreadsheets whose parts would inflate beyond limits."""
    s = settings or get_settings()
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            total = 0
            for info in zf.infolist():
                total += info.file_size
                if info.compress_size and info.file_size / max(info.compress_size, 1) > s.max_zip_compression_ratio * 4:
                    raise UnsafeArchiveError("Spreadsheet has a suspicious compression ratio")
            if total > s.max_zip_total_uncompressed_bytes:
                raise UnsafeArchiveError("Spreadsheet is too large when uncompressed")
    except zipfile.BadZipFile as exc:
        raise UnsafeArchiveError("File has an .xlsx extension but is not a valid Excel workbook") from exc
