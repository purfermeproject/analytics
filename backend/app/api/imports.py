"""Upload, import preview, commit, mapping and rollback endpoints."""
from __future__ import annotations

import io
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import CurrentUser, audit, require
from ..config import get_settings
from ..db import SessionLocal, get_db
from ..exports.builders import to_csv
from ..ingestion import pipeline as P
from ..ingestion.datasets import FIELDS, GRANULARITIES
from ..ingestion.templates import TemplateDef
from ..kpi.analytics import clean
from ..models import ImportError_, ImportRecord, ReportTemplate, UploadBatch
from ..settings_store import get_setting
from ..storage import get_storage

router = APIRouter(prefix="/api", tags=["imports"])


def schedule_sheet_sync(background: BackgroundTasks, db: Session) -> bool:
    s = get_settings()
    cfg = get_setting(db, "sheets") or {}
    if not (s.sheets_auto_sync and cfg.get("auto_sync", True)):
        return False
    if not ((cfg.get("spreadsheet_id") or s.google_sheets_spreadsheet_id) and (s.google_service_account_json or s.google_service_account_file)):
        return False

    def _run():
        from ..sheets.sync import run_sync
        with SessionLocal() as session:
            run_sync(session, "auto")
    import os
    if os.environ.get("VERCEL"):
        # serverless: work after the response may be frozen, so sync before answering (a few seconds)
        try:
            _run()
        except Exception:  # recorded in the sync history; never fail the user's action
            pass
    else:
        background.add_task(_run)
    return True


def import_summary(imp: ImportRecord) -> dict:
    p = imp.preview or {}
    return clean({
        "id": str(imp.id), "batch_id": str(imp.batch_id), "file_name": imp.file_name, "archive_path": imp.archive_path,
        "sheet_name": imp.sheet_name, "status": imp.status, "source_platform": imp.source_platform, "report_type": imp.report_type,
        "template_name": p.get("template_name"), "verification": p.get("verification"), "dataset": imp.dataset,
        "granularity": imp.granularity, "confidence": imp.confidence, "report_start": imp.report_start, "report_end": imp.report_end,
        "total_records": imp.total_records, "inserted_records": imp.inserted_records, "updated_records": imp.updated_records,
        "unchanged_records": imp.unchanged_records, "skipped_records": imp.skipped_records, "failed_records": imp.failed_records,
        "uploaded_by": imp.uploaded_by, "uploaded_at": imp.uploaded_at, "committed_at": imp.committed_at,
        "rolled_back_at": imp.rolled_back_at, "file_size": imp.file_size, "checksum": imp.checksum, "error_details": imp.error_details,
        "new_records": p.get("new_records"), "updated_preview": p.get("updated_records"), "error_count": p.get("error_count"),
        "warning_count": p.get("warning_count"), "missing_product_rows": p.get("missing_product_rows"),
        "note": (p.get("info") or [None])[0],
    })


def _get(db: Session, import_id: str) -> ImportRecord:
    try:
        imp = db.get(ImportRecord, uuid.UUID(import_id))
    except ValueError:
        imp = None
    if imp is None:
        raise HTTPException(404, "Import not found")
    return imp


def _pipeline_error(exc: P.PipelineError):
    raise HTTPException(400, {"message": str(exc), **exc.details})


# --------------------------------------------------------------------------- upload
@router.post("/uploads")
async def upload(request: Request, background: BackgroundTasks, files: list[UploadFile] = File(...), auto_commit: bool = Form(False),
                 db: Session = Depends(get_db), user: CurrentUser = Depends(require("upload"))):
    s = get_settings()
    results = []
    committed = 0
    for uf in files:
        data = await uf.read(s.max_upload_bytes + 1)
        if len(data) > s.max_upload_bytes:
            results.append({"file": uf.filename, "status": "rejected", "error": "File exceeds the upload size limit"})
            continue
        batch = P.process_upload(db, uf.filename or "upload", data, user.email)
        imports = list(db.scalars(select(ImportRecord).where(ImportRecord.batch_id == batch.id).order_by(ImportRecord.archive_path)))
        if auto_commit:
            for imp in imports:
                if imp.status == "ready" and not (imp.preview or {}).get("error_count"):
                    try:
                        P.commit_import(db, imp)
                        committed += 1
                    except P.PipelineError:
                        pass
        audit(db, user, "upload", "upload_batch", str(batch.id), {"file": batch.original_filename, "imports": len(imports)}, request)
        results.append({"batch_id": str(batch.id), "file": batch.original_filename, "status": batch.status, "error": batch.error,
                        "ignored": (batch.details or {}).get("ignored", []), "imports": [import_summary(i) for i in imports]})
    synced = schedule_sheet_sync(background, db) if committed else False
    return {"uploads": results, "auto_committed": committed, "sheets_sync_scheduled": synced}


@router.get("/uploads/{batch_id}/original")
def download_original(batch_id: str, db: Session = Depends(get_db), _: CurrentUser = Depends(require("view_imports"))):
    batch = db.get(UploadBatch, uuid.UUID(batch_id))
    if not batch or not batch.storage_path:
        raise HTTPException(404, "Original upload not found")
    data = get_storage().get(batch.storage_path)
    return Response(data, media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{batch.original_filename}"'})


# --------------------------------------------------------------------------- history & preview
@router.get("/imports")
def list_imports(status: str | None = None, platform: str | None = None, batch_id: str | None = None, limit: int = 100, offset: int = 0,
                 db: Session = Depends(get_db), _: CurrentUser = Depends(require("view_imports"))):
    q = select(ImportRecord)
    if status:
        q = q.where(ImportRecord.status.in_(status.split(",")))
    if platform:
        q = q.where(ImportRecord.source_platform == platform)
    if batch_id:
        q = q.where(ImportRecord.batch_id == uuid.UUID(batch_id))
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(ImportRecord.uploaded_at.desc(), ImportRecord.archive_path).offset(offset).limit(min(limit, 500)))
    return {"total": total, "items": [import_summary(i) for i in rows]}


@router.get("/imports/{import_id}")
def get_import(import_id: str, db: Session = Depends(get_db), _: CurrentUser = Depends(require("view_imports"))):
    imp = _get(db, import_id)
    errors = db.scalars(select(ImportError_).where(ImportError_.import_id == imp.id).order_by(ImportError_.id).limit(200))
    return {**import_summary(imp), "preview": clean(imp.preview), "column_overrides": imp.column_overrides,
            "period_override": [imp.period_override_start, imp.period_override_end] if imp.period_override_start else None,
            "errors": [{"row_number": e.row_number, "sheet_name": e.sheet_name, "column": e.column_name, "severity": e.severity,
                        "reason": e.reason, "raw_value": e.raw_value} for e in errors]}


@router.get("/imports/{import_id}/errors.csv")
def errors_csv(import_id: str, db: Session = Depends(get_db), _: CurrentUser = Depends(require("view_imports"))):
    imp = _get(db, import_id)
    errs = db.scalars(select(ImportError_).where(ImportError_.import_id == imp.id).order_by(ImportError_.row_number))
    data = to_csv(["File", "Worksheet", "Row", "Column", "Severity", "Reason", "Value"],
                  [[e.file_name, e.sheet_name, e.row_number, e.column_name, e.severity, e.reason, e.raw_value] for e in errs])
    return StreamingResponse(io.BytesIO(data), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="errors_{imp.file_name}.csv"'})


@router.get("/imports/{import_id}/raw")
def raw_rows(import_id: str, rows: int = 25, db: Session = Depends(get_db), _: CurrentUser = Depends(require("view_imports"))):
    imp = _get(db, import_id)
    try:
        sheet = P.load_sheet(imp)
    except P.PipelineError as exc:
        _pipeline_error(exc)
    n = min(rows, 100)
    return clean({"rows": [[P._jsonable(v) for v in sheet.grid.iloc[r].tolist()] for r in range(min(n, len(sheet.grid)))],
                  "total_rows": len(sheet.grid), "header_row": (imp.preview or {}).get("header_row", 0)})


# --------------------------------------------------------------------------- actions
class CommitBody(BaseModel):
    force_duplicate: bool = False
    replace_overlapping: bool = False


@router.post("/imports/{import_id}/commit")
def commit(import_id: str, body: CommitBody, request: Request, background: BackgroundTasks, db: Session = Depends(get_db),
           user: CurrentUser = Depends(require("commit_import"))):
    imp = _get(db, import_id)
    try:
        imp = P.commit_import(db, imp, force_duplicate=body.force_duplicate, replace_overlapping=body.replace_overlapping)
    except P.PipelineError as exc:
        _pipeline_error(exc)
    audit(db, user, "import_commit", "import", import_id, {"inserted": imp.inserted_records, "updated": imp.updated_records}, request)
    return {**import_summary(imp), "sheets_sync_scheduled": schedule_sheet_sync(background, db)}


class ReprocessBody(BaseModel):
    ids: list[str] | None = None        # specific imports; default = all imported reports
    platform: str | None = None


@router.post("/imports/reprocess")
def reprocess(body: ReprocessBody, request: Request, background: BackgroundTasks, db: Session = Depends(get_db),
              user: CurrentUser = Depends(require("commit_import"))):
    """Re-read imported reports with the latest mapping rules (fills values added by later fixes)."""
    waiting = ("needs_mapping", "needs_period", "needs_review")
    if body.ids:
        imps = [_get(db, i) for i in body.ids]
    else:
        q = select(ImportRecord).where(ImportRecord.status.in_((*P.COMMITTED_STATUSES, *waiting)))
        if body.platform:
            q = q.where(ImportRecord.source_platform == body.platform)
        imps = list(db.scalars(q.order_by(ImportRecord.uploaded_at)))
    imps = [i for i in imps if i.report_type != "ad_spend_tracker"]  # typed tracker data has no report to re-read
    out = []
    for imp in imps:
        try:
            if imp.status in waiting:
                imp = P.reidentify_import(db, imp)
                out.append({"id": str(imp.id), "file": imp.file_name, "status": imp.status, "recognised_as": (imp.preview or {}).get("template_name"),
                            "updated": 0, "inserted": 0})
            else:
                imp = P.reprocess_import(db, imp)
                out.append({"id": str(imp.id), "file": imp.file_name, "status": imp.status, "updated": imp.updated_records, "inserted": imp.inserted_records})
        except P.PipelineError as exc:
            out.append({"id": str(imp.id), "file": imp.file_name, "status": "error", "error": str(exc)})
    audit(db, user, "import_reprocess", "import", None, {"count": len(out)}, request)
    return {"results": out, "sheets_sync_scheduled": schedule_sheet_sync(background, db) if out else False}


class BatchCommitBody(BaseModel):
    ids: list[str]


@router.post("/imports/commit-batch")
def commit_batch(body: BatchCommitBody, request: Request, background: BackgroundTasks, db: Session = Depends(get_db),
                 user: CurrentUser = Depends(require("commit_import"))):
    out = []
    for i in body.ids:
        imp = _get(db, i)
        try:
            imp = P.commit_import(db, imp)
            out.append({"id": i, "status": imp.status, "inserted": imp.inserted_records, "updated": imp.updated_records})
        except P.PipelineError as exc:
            out.append({"id": i, "status": "error", "error": str(exc), **exc.details})
    audit(db, user, "import_commit_batch", "import", None, {"results": out}, request)
    return {"results": out, "sheets_sync_scheduled": schedule_sheet_sync(background, db) if any(r["status"] in ("committed", "partial") for r in out) else False}


@router.post("/imports/{import_id}/reject")
def reject(import_id: str, request: Request, db: Session = Depends(get_db), user: CurrentUser = Depends(require("commit_import"))):
    imp = _get(db, import_id)
    try:
        imp = P.reject_import(db, imp)
    except P.PipelineError as exc:
        _pipeline_error(exc)
    audit(db, user, "import_reject", "import", import_id, None, request)
    return import_summary(imp)


@router.post("/imports/{import_id}/rollback")
def rollback(import_id: str, request: Request, background: BackgroundTasks, db: Session = Depends(get_db),
             user: CurrentUser = Depends(require("rollback_import"))):
    imp = _get(db, import_id)
    try:
        res = P.rollback_import(db, imp)
    except P.PipelineError as exc:
        _pipeline_error(exc)
    audit(db, user, "import_rollback", "import", import_id, res, request)
    schedule_sheet_sync(background, db)
    return {**import_summary(imp), "rollback": res}


class PeriodBody(BaseModel):
    start: str
    end: str


@router.post("/imports/{import_id}/period")
def set_period(import_id: str, body: PeriodBody, db: Session = Depends(get_db), user: CurrentUser = Depends(require("commit_import"))):
    from datetime import date

    imp = _get(db, import_id)
    try:
        s, e = date.fromisoformat(body.start), date.fromisoformat(body.end)
    except ValueError as exc:
        raise HTTPException(400, "Dates must be YYYY-MM-DD") from exc
    if s > e:
        raise HTTPException(400, "Start date is after end date")
    imp.period_override_start, imp.period_override_end = s, e
    P.build_preview(db, imp)
    db.commit()
    return get_import(import_id, db, user)


class TemplateChoice(BaseModel):
    template_key: str
    header_row: int | None = None
    column_overrides: dict[str, str | None] | None = None


@router.post("/imports/{import_id}/template")
def choose_template(import_id: str, body: TemplateChoice, db: Session = Depends(get_db), user: CurrentUser = Depends(require("commit_import"))):
    imp = _get(db, import_id)
    t = db.scalar(select(ReportTemplate).where(ReportTemplate.key == body.template_key))
    if not t:
        raise HTTPException(404, "Template not found")
    try:
        P.apply_template_to_import(db, imp, t, body.header_row, body.column_overrides)
    except P.PipelineError as exc:
        _pipeline_error(exc)
    return get_import(import_id, db, user)


class ManualMapping(BaseModel):
    name: str = Field(..., min_length=3)
    source_platform: str
    dataset: str
    granularity: str
    header_row: int = 0
    columns: dict[str, str]  # standard field -> source column header
    key_fields: list[str] = Field(default_factory=list)
    date_mode: str = "daily"
    constants: dict[str, str] = Field(default_factory=dict)
    dayfirst: bool = True
    save_as_template: bool = True
    filename_patterns: list[str] = Field(default_factory=list)


@router.post("/imports/{import_id}/mapping")
def manual_mapping(import_id: str, body: ManualMapping, request: Request, db: Session = Depends(get_db),
                   user: CurrentUser = Depends(require("commit_import"))):
    """Create a reusable template from a manual column mapping and apply it."""
    from ..platforms import SOURCE_PLATFORMS

    imp = _get(db, import_id)
    if body.dataset not in FIELDS:
        raise HTTPException(400, "Unknown dataset")
    if body.source_platform not in SOURCE_PLATFORMS:
        raise HTTPException(400, "Unknown source platform")
    cols = {f: {"aliases": [h]} for f, h in body.columns.items() if h}
    from ..ingestion.datasets import DATE_FIELD

    date_field = DATE_FIELD[body.dataset]
    required = [date_field] if body.date_mode == "daily" and date_field in cols else []
    key = f"user_{body.source_platform}_{uuid.uuid4().hex[:8]}"
    constants = dict(body.constants)
    sp = SOURCE_PLATFORMS[body.source_platform]
    if body.dataset == "ad_performance":
        constants.setdefault("ad_platform", sp.get("ad_platform") or body.source_platform)
        if sp.get("sales_channel"):
            constants.setdefault("sales_channel", sp["sales_channel"])
    elif sp.get("sales_channel"):
        constants.setdefault("platform", sp["sales_channel"])
    definition = {
        "key": key, "name": body.name, "source_platform": body.source_platform, "dataset": body.dataset, "granularity": body.granularity,
        "verification": "user", "description": f"Created from manual mapping of {imp.file_name}",
        "identify": {"filename_patterns": body.filename_patterns, "signature_headers": list(body.columns.values())[:6], "min_score": 0.6},
        "columns": cols, "required_fields": required, "key_fields": body.key_fields, "constants": constants,
        "date_mode": body.date_mode, "options": {"dayfirst": body.dayfirst},
    }
    try:
        tdef = TemplateDef.model_validate(definition)
    except Exception as exc:
        raise HTTPException(400, f"Invalid mapping: {exc}") from exc
    row = ReportTemplate(key=key, name=body.name, source_platform=body.source_platform, dataset=body.dataset, granularity=body.granularity,
                         verification="user", is_builtin=False, is_active=body.save_as_template, definition=tdef.model_dump(mode="json"),
                         created_by=user.email)
    db.add(row)
    db.flush()
    try:
        P.apply_template_to_import(db, imp, row, body.header_row, None)
    except P.PipelineError as exc:
        _pipeline_error(exc)
    audit(db, user, "template_create_from_mapping", "report_template", key, {"import": import_id}, request)
    return get_import(import_id, db, user)


@router.get("/mapping/fields")
def mapping_fields(_: CurrentUser = Depends(require("view_imports"))):
    from ..ingestion.datasets import dataset_labels
    from ..platforms import SOURCE_PLATFORMS

    return {"datasets": {k: {"label": dataset_labels()[k], "fields": v, "granularities": GRANULARITIES[k]} for k, v in FIELDS.items()},
            "source_platforms": [{"key": k, "label": v["label"], "kind": v["kind"]} for k, v in SOURCE_PLATFORMS.items()]}
