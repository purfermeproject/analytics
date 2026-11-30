"""Import pipeline: upload → extract → identify → preview → commit / reject / rollback.

Guarantees
----------
* Idempotent: rows are upserted by ``record_key``; re-importing the same data
  changes nothing, overlapping reports update existing rows and insert new ones.
* Blank values in a newer report never overwrite existing values.
* Range-only reports that are fully covered by a newer, longer report are
  superseded (deleted with audit) so totals are never double counted; partial
  overlaps are blocked until the user decides.
* Each commit runs in one transaction: a failure leaves existing data intact.
* Every change is recorded in ``record_changes`` so an import can be rolled back.
"""
from __future__ import annotations

import math
import uuid
from datetime import date, datetime, timezone
from pathlib import PurePosixPath

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import (
    FACT_MODELS,
    ImportError_,
    ImportRecord,
    Product,
    ProductIdentifier,
    RecordChange,
    ReportTemplate,
    UploadBatch,
)
from ..platforms import IDENTIFIER_TYPES, SOURCE_PLATFORMS
from ..settings_store import get_setting
from ..storage import get_storage
from .datasets import CHANNEL_COLUMN, DATE_FIELD, FIELDS
from .parse import ParsedReport, parse_sheet
from .processors import platform_keywords
from .readers import RawSheet, ReadError, read_tables
from .registry import active_templates, to_def
from .safe_zip import ExtractedFile, UnsafeArchiveError, extract_upload, sha256
from .templates import TemplateDef, detect_header_row, identify_sheet, norm_header

COMMITTED_STATUSES = ("committed", "partial")
COMMITTABLE_STATUSES = ("ready", "duplicate_file", "needs_review")
CHUNK = 500
ERROR_LIMIT = 5000


class PipelineError(Exception):
    def __init__(self, message: str, details: dict | None = None):
        super().__init__(message)
        self.details = details or {}


def _now() -> datetime:
    return datetime.now(timezone.utc)


# --------------------------------------------------------------------------- products
class ProductResolver:
    def __init__(self, db: Session):
        self.index: dict[tuple[str, str], int] = {}
        for ident in db.scalars(select(ProductIdentifier)):
            self.index[(ident.id_type, ident.value.strip().lower())] = ident.product_id
        for p in db.scalars(select(Product)):
            self.index[("internal_sku", p.internal_sku.strip().lower())] = p.id

    def resolve(self, channel: str | None, ref: str | None, ref_type: str | None, sku: str | None) -> int | None:
        types = [t for t, meta in IDENTIFIER_TYPES.items() if meta["channel"] in (channel, None)]
        tries: list[tuple[str, str]] = []
        if ref:
            if ref_type:
                tries.append((ref_type, ref))
            tries += [(t, ref) for t in types]
        if sku:
            tries += [(t, sku) for t in types] + [("internal_sku", sku)]
        if ref:
            tries.append(("internal_sku", ref))
        for t, v in tries:
            pid = self.index.get((t, str(v).strip().lower()))
            if pid:
                return pid
        return None


# --------------------------------------------------------------------------- helpers
def _jsonable(v):
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    if isinstance(v, uuid.UUID):
        return str(v)
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    return v


def _row_snapshot(obj, cols: list[str]) -> dict:
    return {c: _jsonable(getattr(obj, c)) for c in cols}


def _restore_value(model, col: str, v):
    if v is None:
        return None
    pytype = model.__table__.columns[col].type.python_type if hasattr(model.__table__.columns[col].type, "python_type") else None
    try:
        if pytype is date:
            return date.fromisoformat(v)
        if pytype is datetime:
            return datetime.fromisoformat(v)
        if pytype is uuid.UUID:
            return uuid.UUID(v)
    except (TypeError, ValueError):
        return v
    return v


def _differs(a, b) -> bool:
    if isinstance(a, float) or isinstance(b, float):
        try:
            return a is None or b is None or abs(float(a) - float(b)) > 1e-6
        except (TypeError, ValueError):
            return a != b
    return a != b


def fact_columns(model) -> list[str]:
    return [c for c in model.__table__.columns.keys() if c not in ("id", "created_at", "updated_at")]


def _storage_prefix(batch_id: uuid.UUID) -> str:
    now = _now()
    return f"uploads/{now:%Y/%m}/{batch_id}"


def load_sheet(imp: ImportRecord) -> RawSheet:
    if not imp.storage_path:
        raise PipelineError("Original file for this import is not available in storage")
    data = get_storage().get(imp.storage_path)
    f = ExtractedFile(imp.archive_path, imp.file_name, data, sha256(data))
    for sh in read_tables(f):
        if (sh.sheet_name or None) == (imp.sheet_name or None):
            return sh
    raise PipelineError(f"Worksheet '{imp.sheet_name}' not found in {imp.file_name}")


def _template_for(db: Session, imp: ImportRecord) -> tuple[ReportTemplate | None, TemplateDef | None]:
    if not imp.template_id:
        return None, None
    row = db.get(ReportTemplate, imp.template_id)
    return (row, to_def(row)) if row else (None, None)


def _parse(db: Session, imp: ImportRecord, tdef: TemplateDef, sheet: RawSheet) -> ParsedReport:
    period = (imp.period_override_start, imp.period_override_end) if imp.period_override_start and imp.period_override_end else None
    return parse_sheet(
        sheet, tdef, header_row=imp.header_row, column_overrides=imp.column_overrides, period_override=period,
        fx_rates=get_setting(db, "fx_rates") or {}, customer_hash_salt=get_settings().customer_hash_salt,
        default_currency=get_settings().default_currency,
    )


def _channel_value(tdef: TemplateDef) -> str | None:
    col = CHANNEL_COLUMN[tdef.dataset]
    if col is None:
        return None
    return tdef.constants.get(col) or SOURCE_PLATFORMS.get(tdef.source_platform, {}).get("sales_channel")


def to_rows(parsed: ParsedReport, tdef: TemplateDef, imp: ImportRecord, resolver: ProductResolver) -> list[dict]:
    model = FACT_MODELS[tdef.dataset]
    cols = set(fact_columns(model))
    channel_col = CHANNEL_COLUMN[tdef.dataset]
    channel = _channel_value(tdef)
    ad_platform = tdef.constants.get("ad_platform") or SOURCE_PLATFORMS.get(tdef.source_platform, {}).get("ad_platform")
    rows = []
    source_report = imp.file_name + (f" [{imp.sheet_name}]" if imp.sheet_name else "")
    for rec in parsed.records:
        row = {k: v for k, v in rec.items() if k in cols}
        row["source_platform"] = tdef.source_platform
        row["granularity"] = tdef.granularity
        row["source_report"] = source_report
        if channel_col:
            row[channel_col] = row.get(channel_col) or channel
        if tdef.dataset == "ad_performance":
            row["ad_platform"] = row.get("ad_platform") or ad_platform
        if rec.get("product_ref") or rec.get("sku"):
            row["product_ref_type"] = tdef.options.product_ref_type if rec.get("product_ref") else "sku"
            row["product_id"] = resolver.resolve(
                channel or SOURCE_PLATFORMS.get(tdef.source_platform, {}).get("sales_channel"),
                rec.get("product_ref"), tdef.options.product_ref_type, rec.get("sku"),
            )
        row["_row"] = rec["_row"]
        rows.append(row)
    return rows


def _existing(db: Session, model, keys: list[str]) -> dict[str, object]:
    out: dict[str, object] = {}
    for i in range(0, len(keys), CHUNK):
        part = keys[i : i + CHUNK]
        for obj in db.scalars(select(model).where(model.record_key.in_(part))):
            out[obj.record_key] = obj
    return out


def _range_overlaps(db: Session, model, tdef: TemplateDef, rows: list[dict]) -> tuple[list, list]:
    """Existing range-only rows overlapping incoming range rows.
    Returns (superseded rows fully covered by the new report, conflicting rows)."""
    periods = {(r["period_start"], r["period_end"]) for r in rows if not r.get("is_daily")}
    if not periods:
        return [], []
    keys = {r["record_key"] for r in rows}
    accounts = {r.get("account_id") for r in rows if r.get("account_id")} if tdef.dataset == "ad_performance" else set()
    lo, hi = min(p[0] for p in periods), max(p[1] for p in periods)
    q = select(model).where(
        model.source_platform == tdef.source_platform, model.granularity == tdef.granularity,
        model.is_daily.is_(False), model.period_start <= hi, model.period_end >= lo,
    )
    if accounts:
        q = q.where(or_(model.account_id.in_(accounts), model.account_id.is_(None)))
    superseded, conflicts = [], []
    for obj in db.scalars(q):
        if obj.record_key in keys:
            continue
        overlapping = [p for p in periods if obj.period_start <= p[1] and obj.period_end >= p[0]]
        if not overlapping:
            continue
        if any(p[0] <= obj.period_start and obj.period_end <= p[1] for p in overlapping):
            superseded.append(obj)
        else:
            conflicts.append(obj)
    return superseded, conflicts


# --------------------------------------------------------------------------- upload
def process_upload(db: Session, filename: str, data: bytes, user_email: str | None) -> UploadBatch:
    batch = UploadBatch(id=uuid.uuid4(), original_filename=PurePosixPath(filename.replace("\\", "/")).name,
                        file_size=len(data), checksum=sha256(data), uploaded_by=user_email)
    storage = get_storage()
    prefix = _storage_prefix(batch.id)
    batch.storage_path = storage.put(f"{prefix}/original/{batch.original_filename}", data)
    try:
        extracted = extract_upload(filename, data)
    except UnsafeArchiveError as exc:
        batch.status, batch.error = "rejected", str(exc)
        db.add(batch)
        db.commit()
        return batch
    batch.details = {"ignored": extracted.ignored, "files": len(extracted.files)}
    # store every original file before writing import rows (keeps storage and DB writes separate)
    paths = {f.archive_path: storage.put(f"{prefix}/files/{f.checksum}{f.extension}", f.data) for f in extracted.files}
    db.add(batch)
    templates = active_templates(db)
    keywords = platform_keywords()
    for f in extracted.files:
        path = paths[f.archive_path]
        try:
            sheets = read_tables(f)
        except (ReadError, UnsafeArchiveError) as exc:
            db.add(ImportRecord(batch_id=batch.id, file_name=f.filename, archive_path=f.archive_path, checksum=f.checksum,
                                file_size=f.size, storage_path=path, uploaded_by=user_email, status="unreadable",
                                error_details=str(exc)))
            continue
        if not sheets:
            db.add(ImportRecord(batch_id=batch.id, file_name=f.filename, archive_path=f.archive_path, checksum=f.checksum,
                                file_size=f.size, storage_path=path, uploaded_by=user_email, status="empty",
                                error_details="File contains no data"))
            continue
        for sheet in sheets:
            ident = identify_sheet(sheet, [t for _, t in templates], keywords)
            if ident.best is None and (len(sheet.grid) < 2 or sheet.grid.shape[1] < 2):
                batch.details.setdefault("ignored", []).append({"path": sheet.label, "reason": "Worksheet has no tabular data"})
                continue
            imp = ImportRecord(batch_id=batch.id, file_name=f.filename, archive_path=f.archive_path, sheet_name=sheet.sheet_name,
                               checksum=f.checksum, file_size=f.size, storage_path=path, uploaded_by=user_email, status="pending")
            imp.confidence = ident.confidence
            alternatives = [
                {"template_key": c.template.key, "name": c.template.name, "score": c.score, "reasons": c.reasons}
                for c in ident.candidates
            ]
            if ident.best:
                row = next(r for r, t in templates if t.key == ident.best.template.key)
                imp.template_id, imp.report_type = row.id, row.key
                imp.source_platform, imp.dataset, imp.granularity = row.source_platform, row.dataset, row.granularity
                imp.header_row = ident.best.header_row
            db.add(imp)
            db.flush()
            build_preview(db, imp, sheet, identification={"ambiguous": ident.ambiguous, "alternatives": alternatives})
    db.commit()
    return batch


# --------------------------------------------------------------------------- preview
def _unknown_preview(imp: ImportRecord, sheet: RawSheet, identification: dict | None) -> dict:
    from .registry import load_builtin_templates

    aliases = {norm_header(a) for t in load_builtin_templates() for spec in t.columns.values() for a in spec.aliases if not a.startswith("re:")}
    hr = imp.header_row if imp.header_row is not None else detect_header_row(sheet, aliases)
    headers = ["" if h is None else str(h).strip() for h in sheet.grid.iloc[hr].tolist()] if len(sheet.grid) else []
    sample = [[_jsonable(v) for v in sheet.grid.iloc[r].tolist()] for r in range(hr + 1, min(hr + 11, len(sheet.grid)))]
    return {
        "identified": False, "header_row": hr, "detected_columns": [h for h in headers if h], "sample_rows": sample,
        "total_rows": max(len(sheet.grid) - hr - 1, 0), **(identification or {}),
    }


def build_preview(db: Session, imp: ImportRecord, sheet: RawSheet | None = None, identification: dict | None = None) -> ImportRecord:
    """(Re)compute the import preview and validation errors without changing fact data."""
    sheet = sheet or load_sheet(imp)
    prev_ident = {k: (imp.preview or {}).get(k) for k in ("ambiguous", "alternatives")} if imp.preview else {}
    identification = identification or prev_ident
    db.execute(delete(ImportError_).where(ImportError_.import_id == imp.id))
    trow, tdef = _template_for(db, imp)
    if tdef is None:
        imp.status = "needs_mapping"
        imp.preview = _unknown_preview(imp, sheet, identification)
        imp.total_records = imp.preview["total_rows"]
        db.flush()
        return imp

    parsed = _parse(db, imp, tdef, sheet)
    model = FACT_MODELS[tdef.dataset]
    resolver = ProductResolver(db)
    rows = to_rows(parsed, tdef, imp, resolver)
    existing = _existing(db, model, [r["record_key"] for r in rows])
    cols = fact_columns(model)
    new = updated = unchanged = 0
    for r in rows:
        obj = existing.get(r["record_key"])
        if obj is None:
            new += 1
        elif any(c in r and r[c] is not None and _differs(getattr(obj, c), r[c]) for c in cols
                 if c not in ("record_key", "import_id", "last_import_id", "source_report")):
            updated += 1
        else:
            unchanged += 1
    missing: dict[tuple, int] = {}
    for r in rows:
        if r.get("product_id") is None and (r.get("product_ref") or r.get("sku")):
            k = (r.get("product_ref") or r.get("sku"), r.get("product_ref_type"), r.get("product_name_raw"))
            missing[k] = missing.get(k, 0) + 1
    superseded, conflicts = _range_overlaps(db, model, tdef, rows)
    dup_of = db.scalar(select(ImportRecord.id).where(
        ImportRecord.checksum == imp.checksum, ImportRecord.id != imp.id,
        ImportRecord.status.in_(COMMITTED_STATUSES),
        (ImportRecord.sheet_name == imp.sheet_name) if imp.sheet_name else ImportRecord.sheet_name.is_(None),
    ).limit(1)) if rows else None  # empty exports (e.g. "No data available.") are identical for every month

    for e in parsed.errors[:ERROR_LIMIT]:
        db.add(ImportError_(import_id=imp.id, **e))
    row_errors = parsed.row_errors
    in_file_dupes = sum(1 for e in parsed.errors if "duplicate" in e["reason"].lower())
    imp.report_start, imp.report_end = (parsed.period or (None, None))
    imp.total_records = parsed.data_rows
    imp.failed_records = len(row_errors)
    imp.skipped_records = parsed.skipped_rows
    fields = FIELDS[tdef.dataset]
    imp.preview = {
        "identified": True,
        "template_key": tdef.key, "template_name": tdef.name, "verification": tdef.verification,
        "platform": tdef.source_platform, "platform_label": SOURCE_PLATFORMS.get(tdef.source_platform, {}).get("label"),
        "dataset": tdef.dataset, "granularity": tdef.granularity, "date_mode": tdef.date_mode,
        "confidence": float(imp.confidence or 0), **identification,
        "header_row": parsed.header_row,
        "detected_columns": [h for h in parsed.headers if h],
        "mapped_columns": {f: {"header": h, "label": fields[f]["label"]} for f, h in parsed.column_map.items()},
        "unmapped_columns": parsed.unmapped_columns,
        "unmapped_fields": [f for f in tdef.columns if f not in parsed.column_map],
        "total_rows": parsed.data_rows, "valid_records": len(rows),
        "new_records": new, "updated_records": updated, "unchanged_records": unchanged,
        "duplicate_rows_in_file": in_file_dupes,
        "error_count": len(row_errors), "warning_count": len(parsed.warnings), "skipped_rows": parsed.skipped_rows,
        "missing_products": [{"ref": k[0], "ref_type": k[1], "name": k[2], "rows": n} for k, n in sorted(missing.items(), key=lambda x: -x[1])[:200]],
        "missing_product_rows": sum(missing.values()),
        "date_range": [d.isoformat() for d in parsed.period] if parsed.period else None,
        "period_source": parsed.period_source,
        "report_issues": parsed.report_issues,
        "supersedes_records": len(superseded),
        "range_conflicts": [{"period_start": o.period_start.isoformat(), "period_end": o.period_end.isoformat(),
                             "source_report": o.source_report} for o in conflicts[:50]],
        "range_conflict_count": len(conflicts),
        "duplicate_file_of": str(dup_of) if dup_of else None,
        "sample_records": [{k: _jsonable(v) for k, v in r.items() if k not in ("record_key",)} for r in rows[:10]],
    }
    if not rows and (parsed.data_rows or parsed.no_data_message) and not parsed.report_issues:
        period = f" for {parsed.period[0]:%d %b %Y} – {parsed.period[1]:%d %b %Y}" if parsed.period else ""
        why = (f"the report says “{parsed.no_data_message.strip()}”" if not parsed.data_rows
               else f"all {parsed.data_rows} rows show zero spend and zero clicks")
        imp.preview["info"] = [f"No activity in this file{period}: {why}, so there is nothing to add. "
                               "This is normal for a month when no ads were running."]
    if parsed.report_issues:
        imp.status = "needs_period" if any("period" in i.lower() for i in parsed.report_issues) else "needs_mapping"
    elif dup_of:
        imp.status = "duplicate_file"
    elif identification.get("ambiguous") or conflicts:
        imp.status = "needs_review"
    else:
        imp.status = "ready"
    db.flush()
    return imp


# --------------------------------------------------------------------------- commit
def commit_import(db: Session, imp: ImportRecord, *, force_duplicate: bool = False, replace_overlapping: bool = False,
                  prune_own_rows: bool = False) -> ImportRecord:
    if imp.status not in COMMITTABLE_STATUSES:
        raise PipelineError(f"Import cannot be committed from status '{imp.status}'")
    if imp.status == "duplicate_file" and not force_duplicate:
        raise PipelineError("This exact file was already imported. Confirm re-import to continue.", {"code": "duplicate_file"})
    trow, tdef = _template_for(db, imp)
    if tdef is None:
        raise PipelineError("No report template selected")
    sheet = load_sheet(imp)
    parsed = _parse(db, imp, tdef, sheet)
    if parsed.report_issues:
        raise PipelineError("; ".join(parsed.report_issues))
    model = FACT_MODELS[tdef.dataset]
    cols = fact_columns(model)
    resolver = ProductResolver(db)
    rows = to_rows(parsed, tdef, imp, resolver)
    superseded, conflicts = _range_overlaps(db, model, tdef, rows)
    if conflicts and not replace_overlapping:
        raise PipelineError(
            f"{len(conflicts)} existing records cover a period that only partly overlaps this report. "
            "Confirm 'replace overlapping records' or reject this import.", {"code": "range_conflict"})
    try:
        inserted = updated = unchanged = 0
        for obj in superseded + (conflicts if replace_overlapping else []):
            db.add(RecordChange(import_id=imp.id, table_name=model.__tablename__, record_key=obj.record_key,
                                action="delete", previous=_row_snapshot(obj, cols)))
            db.delete(obj)
        db.flush()
        if prune_own_rows:
            # re-processing: rows this import created earlier that the file no longer produces
            # (e.g. a mapping fix moved them to the correct month) are removed, with audit
            new_keys = {r["record_key"] for r in rows}
            # any row whose current values came from this import (even if another import created it)
            for obj in db.scalars(select(model).where(model.last_import_id == imp.id)):
                if obj.record_key not in new_keys:
                    db.add(RecordChange(import_id=imp.id, table_name=model.__tablename__, record_key=obj.record_key,
                                        action="delete", previous=_row_snapshot(obj, cols)))
                    db.delete(obj)
            db.flush()
        existing = _existing(db, model, [r["record_key"] for r in rows])
        for r in rows:
            r.pop("_row", None)
            obj = existing.get(r["record_key"])
            if obj is None:
                obj = model(**r, import_id=imp.id, last_import_id=imp.id)
                db.add(obj)
                db.add(RecordChange(import_id=imp.id, table_name=model.__tablename__, record_key=r["record_key"], action="insert"))
                inserted += 1
                continue
            changes = {c: r[c] for c in cols if c in r and r[c] is not None and c not in ("record_key", "import_id", "source_report")
                       and _differs(getattr(obj, c), r[c])}
            if not changes:
                unchanged += 1
                continue
            prev = {c: _jsonable(getattr(obj, c)) for c in changes}
            prev["last_import_id"] = _jsonable(obj.last_import_id)
            prev["source_report"] = obj.source_report
            for c, v in changes.items():
                setattr(obj, c, v)
            obj.last_import_id = imp.id
            obj.source_report = r.get("source_report", obj.source_report)
            db.add(RecordChange(import_id=imp.id, table_name=model.__tablename__, record_key=r["record_key"], action="update", previous=prev))
            updated += 1
        db.execute(delete(ImportError_).where(ImportError_.import_id == imp.id))
        for e in parsed.errors[:ERROR_LIMIT]:
            db.add(ImportError_(import_id=imp.id, **e))
        imp.inserted_records, imp.updated_records, imp.unchanged_records = inserted, updated, unchanged
        imp.failed_records = len(parsed.row_errors)
        imp.skipped_records = parsed.skipped_rows
        imp.total_records = parsed.data_rows
        imp.report_start, imp.report_end = (parsed.period or (imp.report_start, imp.report_end))
        imp.status = "partial" if parsed.row_errors else "committed"
        imp.committed_at = _now()
        imp.preview = {**(imp.preview or {}), "superseded_records": len(superseded) + (len(conflicts) if replace_overlapping else 0)}
        db.commit()
    except Exception as exc:
        db.rollback()
        imp = db.get(ImportRecord, imp.id)
        imp.status = "failed"
        imp.error_details = f"Import failed and was rolled back; existing data is unchanged. {type(exc).__name__}: {exc}"
        db.commit()
        raise PipelineError(imp.error_details) from exc
    return imp


def reidentify_import(db: Session, imp: ImportRecord) -> ImportRecord:
    """Retry report identification for an upload that was not recognised (e.g. uploaded
    before a template for its format existed). Stays 'needs_mapping' if still unknown."""
    if imp.status not in ("needs_mapping", "needs_period", "needs_review"):
        raise PipelineError(f"Report is not waiting for identification (status: {imp.status})")
    sheet = load_sheet(imp)
    templates = active_templates(db)
    ident = identify_sheet(sheet, [t for _, t in templates], platform_keywords())
    if ident.best is None:
        build_preview(db, imp, sheet)
        db.commit()
        return imp
    row = next(r for r, t in templates if t.key == ident.best.template.key)
    if imp.template_id != row.id:
        imp.template_id, imp.report_type = row.id, row.key
        imp.source_platform, imp.dataset, imp.granularity = row.source_platform, row.dataset, row.granularity
        imp.header_row, imp.column_overrides = ident.best.header_row, None
    imp.confidence = ident.confidence
    alternatives = [{"template_key": c.template.key, "name": c.template.name, "score": c.score, "reasons": c.reasons} for c in ident.candidates]
    build_preview(db, imp, sheet, identification={"ambiguous": ident.ambiguous, "alternatives": alternatives})
    db.commit()
    return imp


def reprocess_import(db: Session, imp: ImportRecord) -> ImportRecord:
    """Re-read an already imported file with the current template and processor rules and
    upsert the result (e.g. after a mapping fix). Changes are audited under the same import,
    so a later rollback still restores the state before this import."""
    if imp.status not in COMMITTED_STATUSES:
        raise PipelineError(f"Only imported reports can be re-processed (status: {imp.status})")
    prev_status = imp.status
    imp.status = "duplicate_file"
    try:
        return commit_import(db, imp, force_duplicate=True, replace_overlapping=True, prune_own_rows=True)
    except PipelineError:
        imp = db.get(ImportRecord, imp.id)
        if imp.status == "duplicate_file":
            imp.status = prev_status
            db.commit()
        raise


def reject_import(db: Session, imp: ImportRecord) -> ImportRecord:
    if imp.status in COMMITTED_STATUSES:
        raise PipelineError("Committed imports must be rolled back, not rejected")
    imp.status = "rejected"
    db.commit()
    return imp


# --------------------------------------------------------------------------- rollback
def rollback_import(db: Session, imp: ImportRecord) -> dict:
    if imp.status not in COMMITTED_STATUSES:
        raise PipelineError(f"Only committed imports can be rolled back (status: {imp.status})")
    changes = list(db.scalars(select(RecordChange).where(RecordChange.import_id == imp.id).order_by(RecordChange.id.desc())))
    by_table: dict[str, list[RecordChange]] = {}
    for ch in changes:
        by_table.setdefault(ch.table_name, []).append(ch)
    models = {m.__tablename__: m for m in FACT_MODELS.values()}
    # Replay the changes newest-first against a simulated state so that an import that was
    # re-processed (insert → delete → insert of the same key) rolls back cleanly, while any
    # record changed by a LATER import is reported as a conflict.
    state: dict[tuple[str, str], tuple[bool, object]] = {}  # key -> (exists, last_import_id)
    for table, chs in by_table.items():
        found = _existing(db, models[table], list({c.record_key for c in chs}))
        for c in chs:
            obj = found.get(c.record_key)
            state[(table, c.record_key)] = (obj is not None, obj.last_import_id if obj is not None else None)
    conflicts = []
    for c in changes:
        k = (c.table_name, c.record_key)
        exists, last = state[k]
        prev_last = (c.previous or {}).get("last_import_id")
        if c.action in ("insert", "update"):
            if not exists or str(last) != str(imp.id):
                conflicts.append(c.record_key)
                continue
            state[k] = (c.action == "update", prev_last if c.action == "update" else None)
        elif c.action == "delete":
            if exists:
                conflicts.append(c.record_key)
                continue
            state[k] = (True, prev_last)
    if conflicts:
        later = db.scalars(select(ImportRecord.file_name).join(RecordChange, RecordChange.import_id == ImportRecord.id).where(
            RecordChange.record_key.in_(conflicts[:500]), ImportRecord.id != imp.id,
            ImportRecord.status.in_(COMMITTED_STATUSES)).distinct()).all()
        raise PipelineError(
            f"{len(conflicts)} records were changed by later imports. Roll back those imports first.",
            {"code": "rollback_conflict", "later_imports": list(later)})
    restored = deleted = reinserted = 0
    try:
        for c in changes:
            model = models[c.table_name]
            obj = db.scalar(select(model).where(model.record_key == c.record_key))
            if c.action == "insert":
                db.delete(obj)
                deleted += 1
            elif c.action == "update":
                for col, v in (c.previous or {}).items():
                    setattr(obj, col, _restore_value(model, col, v))
                restored += 1
            elif c.action == "delete":
                vals = {col: _restore_value(model, col, v) for col, v in (c.previous or {}).items()}
                db.add(model(**vals))
                reinserted += 1
            db.flush()
        db.execute(delete(RecordChange).where(RecordChange.import_id == imp.id))
        imp.status = "rolled_back"
        imp.rolled_back_at = _now()
        db.commit()
    except Exception as exc:
        db.rollback()
        raise PipelineError(f"Rollback failed and was aborted; data is unchanged. {exc}") from exc
    return {"deleted": deleted, "restored": restored, "reinserted": reinserted}


# --------------------------------------------------------------------------- product relinking
def relink_products(db: Session) -> int:
    """Attach product IDs to fact rows imported before their identifiers existed."""
    resolver = ProductResolver(db)
    n = 0
    for dataset, model in FACT_MODELS.items():
        channel_col = CHANNEL_COLUMN[dataset]
        q = select(model).where(model.product_id.is_(None), or_(model.product_ref.is_not(None), *( [model.sku.is_not(None)] if hasattr(model, "sku") else [])))
        for obj in db.scalars(q):
            channel = getattr(obj, channel_col) if channel_col else getattr(obj, "sales_channel", None)
            pid = resolver.resolve(channel, obj.product_ref, obj.product_ref_type, getattr(obj, "sku", None))
            if pid:
                obj.product_id = pid
                n += 1
    db.commit()
    return n


def apply_template_to_import(db: Session, imp: ImportRecord, template: ReportTemplate, header_row: int | None = None,
                             column_overrides: dict | None = None) -> ImportRecord:
    imp.template_id, imp.report_type = template.id, template.key
    imp.source_platform, imp.dataset, imp.granularity = template.source_platform, template.dataset, template.granularity
    imp.header_row = header_row
    imp.column_overrides = column_overrides
    if imp.preview:
        imp.preview = {**imp.preview, "ambiguous": False}
    build_preview(db, imp)
    db.commit()
    return imp


__all__ = [
    "PipelineError", "process_upload", "build_preview", "commit_import", "reject_import", "rollback_import",
    "relink_products", "apply_template_to_import", "load_sheet", "ProductResolver", "DATE_FIELD",
]
