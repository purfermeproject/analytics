"""Configurable report templates: definitions, header matching and identification.

A template describes ONE report format: how to recognise it (file name, sheet
name, signature headers) and how its columns map onto a standard dataset.
Templates are JSON (see ``app/templates/*.json`` and docs/MAPPING_ENGINE.md);
built-in starter templates are seeded into the ``report_templates`` table and
users can create new ones through the manual mapping interface.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from pydantic import BaseModel, Field, field_validator, model_validator

from .datasets import FIELDS, GRANULARITIES
from .normalize import parse_date_series
from .readers import RawSheet

HEADER_SCAN_ROWS = 40


def norm_header(value) -> str:
    s = "" if value is None else str(value)
    s = s.replace("﻿", "").replace("₹", " inr ").lower()
    s = re.sub(r"[^0-9a-z]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


class ColumnSpec(BaseModel):
    aliases: list[str] = Field(default_factory=list)
    transform: str | None = None  # negate | abs
    date_formats: list[str] | None = None


class IdentifyRules(BaseModel):
    filename_patterns: list[str] = Field(default_factory=list)
    sheet_patterns: list[str] = Field(default_factory=list)
    signature_headers: list[str] = Field(default_factory=list)
    exclude_headers: list[str] = Field(default_factory=list)
    # Generic templates (formats not yet validated against original files) only
    # match when the platform name appears in the file / ZIP / folder path.
    require_path_keyword: bool = False
    min_score: float = 0.55


class TemplateOptions(BaseModel):
    dayfirst: bool = True
    date_formats: list[str] = Field(default_factory=list)
    skip_row_patterns: list[str] = Field(default_factory=lambda: [r"^total\b", r"^grand total", r"^totals?:"])
    derive_net_sales: bool = True
    derive_gross_from_unit_price: bool = False
    product_ref_type: str | None = None  # identifier type of product_ref, e.g. amazon_asin
    key_includes_period: bool = True
    aggregate_duplicate_keys: bool = False


class TemplateDef(BaseModel):
    key: str
    name: str
    source_platform: str
    dataset: str
    granularity: str
    verification: str = "unverified"
    description: str = ""
    notes: str = ""
    identify: IdentifyRules = Field(default_factory=IdentifyRules)
    columns: dict[str, ColumnSpec]
    required_fields: list[str] = Field(default_factory=list)
    key_fields: list[str] = Field(default_factory=list)
    constants: dict[str, str | float | int | bool | None] = Field(default_factory=dict)
    date_mode: str = "daily"  # daily | range | snapshot
    options: TemplateOptions = Field(default_factory=TemplateOptions)
    processor: str | None = None

    @field_validator("columns", mode="before")
    @classmethod
    def _coerce_columns(cls, v):
        return {k: ({"aliases": spec} if isinstance(spec, list) else spec) for k, spec in (v or {}).items()}

    @model_validator(mode="after")
    def _check(self):
        if self.dataset not in FIELDS:
            raise ValueError(f"Unknown dataset '{self.dataset}'")
        valid = FIELDS[self.dataset]
        bad = [f for f in self.columns if f not in valid]
        if bad:
            raise ValueError(f"Unknown fields for {self.dataset}: {bad}")
        if self.granularity not in {g["key"] for g in GRANULARITIES[self.dataset]}:
            raise ValueError(f"Unknown granularity '{self.granularity}' for {self.dataset}")
        for f in self.required_fields:
            if f not in self.columns and f not in self.constants:
                raise ValueError(f"Required field '{f}' has no column mapping")
        for kf in self.key_fields:
            for part in kf.split("|"):
                if part not in valid:
                    raise ValueError(f"Key field '{part}' is not a {self.dataset} field")
        if self.date_mode not in ("daily", "range", "snapshot"):
            raise ValueError("date_mode must be daily, range or snapshot")
        return self


# --------------------------------------------------------------------------- matching
def _alias_matches(alias: str, header_norm: str) -> bool:
    if alias.startswith("re:"):
        return re.search(alias[3:], header_norm) is not None
    return norm_header(alias) == header_norm


def match_columns(headers: list, template: TemplateDef) -> dict[str, int]:
    """Map standard fields to column indexes. Exact aliases win over regex aliases;
    each source column is used at most once; alias order expresses priority."""
    normed = [norm_header(h) for h in headers]
    used: set[int] = set()
    result: dict[str, int] = {}
    for regex_pass in (False, True):
        for field_name, spec in template.columns.items():
            if field_name in result:
                continue
            for alias in spec.aliases:
                if alias.startswith("re:") != regex_pass:
                    continue
                hit = next((i for i, h in enumerate(normed) if h and i not in used and _alias_matches(alias, h)), None)
                if hit is not None:
                    result[field_name] = hit
                    used.add(hit)
                    break
    return result


def _row_values(sheet: RawSheet, r: int) -> list:
    return [None if v is None else v for v in sheet.grid.iloc[r].tolist()]


def _non_empty(cells: list) -> int:
    return sum(1 for c in cells if c is not None and str(c).strip() != "")


@dataclass
class Candidate:
    template: TemplateDef
    score: float
    header_row: int
    column_map: dict[str, int]
    missing_required: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)


def _regex_any(patterns: list[str], text: str) -> bool:
    return any(re.search(p, text, re.IGNORECASE) for p in patterns)


def score_template(sheet: RawSheet, template: TemplateDef, platform_hint: bool = False) -> Candidate:
    best: Candidate | None = None
    nrows = min(HEADER_SCAN_ROWS, len(sheet.grid))
    for r in range(nrows):
        cells = _row_values(sheet, r)
        if _non_empty(cells) < 2:
            continue
        cmap = match_columns(cells, template)
        if not cmap:
            continue
        normed = [norm_header(c) for c in cells]
        missing = [f for f in template.required_fields if f not in cmap and f not in template.constants]
        reasons: list[str] = []
        if any(any(_alias_matches(a, h) for h in normed if h) for a in template.identify.exclude_headers):
            score = 0.0
            reasons.append("excluded by header rule")
        elif template.identify.require_path_keyword and not platform_hint:
            score = 0.0
            reasons.append("platform name not found in file path (required for this template)")
        elif missing:
            score = 0.3 * len(cmap) / max(len(template.columns), 1)
            reasons.append(f"missing required: {', '.join(missing)}")
        else:
            coverage = len(cmap) / max(len(template.columns), 1)
            sigs = template.identify.signature_headers
            sig = (sum(1 for a in sigs if any(_alias_matches(a, h) for h in normed if h)) / len(sigs)) if sigs else coverage
            path = sheet.file.archive_path
            fname_hit = _regex_any(template.identify.filename_patterns, path)
            sheet_hit = bool(sheet.sheet_name) and _regex_any(template.identify.sheet_patterns, sheet.sheet_name or "")
            score = 0.40 + 0.25 * coverage + 0.20 * sig + 0.07 * fname_hit + 0.03 * sheet_hit + 0.05 * platform_hint
            reasons.append(f"coverage {coverage:.0%}, signature {sig:.0%}")
            if fname_hit:
                reasons.append("file name matches")
            if platform_hint:
                reasons.append("platform name in path")
        cand = Candidate(template, round(score, 4), r, cmap, missing, reasons)
        if best is None or cand.score > best.score or (cand.score == best.score and len(cmap) > len(best.column_map)):
            best = cand
    return best or Candidate(template, 0.0, 0, {}, list(template.required_fields), ["no matching header row"])


@dataclass
class Identification:
    best: Candidate | None
    candidates: list[Candidate]
    ambiguous: bool

    @property
    def confidence(self) -> float:
        return self.best.score if self.best else 0.0


def identify_sheet(sheet: RawSheet, templates: list[TemplateDef], platform_keywords: dict[str, list[str]]) -> Identification:
    path = sheet.file.archive_path.lower()
    cands = []
    for t in templates:
        hint = any(k in path for k in platform_keywords.get(t.source_platform, []))
        cands.append(score_template(sheet, t, hint))
    cands.sort(key=lambda c: c.score, reverse=True)
    top = [c for c in cands if c.score >= c.template.identify.min_score]
    if not top:
        return Identification(None, cands[:5], False)
    best = top[0]
    ambiguous = len(top) > 1 and (best.score - top[1].score) < 0.02 and top[1].template.key != best.template.key
    return Identification(best, cands[:5], ambiguous)


def detect_header_row(sheet: RawSheet, known_aliases: set[str]) -> int:
    """Generic header detection for unknown reports (used by manual mapping)."""
    best_row, best_score = 0, -1.0
    for r in range(min(HEADER_SCAN_ROWS, len(sheet.grid))):
        cells = _row_values(sheet, r)
        filled = _non_empty(cells)
        if filled < 2:
            continue
        texts = [c for c in cells if isinstance(c, str) and c.strip()]
        known = sum(1 for c in texts if norm_header(c) in known_aliases)
        score = known * 3 + len(texts) / max(filled, 1) * filled * 0.5
        if score > best_score:
            best_row, best_score = r, score
    return best_row


# --------------------------------------------------------------------------- period detection
_MONTHS = "jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec|january|february|march|april|june|july|august|september|october|november|december"
_DATE_TOKEN = re.compile(
    rf"(\d{{4}}-\d{{1,2}}-\d{{1,2}}|\d{{1,2}}[/.-]\d{{1,2}}[/.-]\d{{2,4}}|\d{{1,2}}[ -](?:{_MONTHS})[a-z]*[ ,-]+\d{{4}}|(?:{_MONTHS})[a-z]*\.? \d{{1,2}},? \d{{4}}|\d{{8}})",
    re.IGNORECASE,
)
_MONTH_YEAR = re.compile(rf"(?<![a-z])({_MONTHS})[a-z]*[ _\-.]*(20\d{{2}})(?!\d)", re.IGNORECASE)
_YEAR_MONTH = re.compile(r"(?<!\d)(20\d{2})[_\-.](0[1-9]|1[0-2])(?![\d\-])")


def detect_period(texts: list[str], dayfirst: bool = True) -> tuple[date, date] | None:
    """Find a reporting period in preamble lines or a file name."""
    import calendar
    from datetime import datetime

    found: list[date] = []
    for t in texts:
        if not t:
            continue
        tokens = [m.group(0).replace(",", ", ").replace("  ", " ") for m in _DATE_TOKEN.finditer(t)]
        if tokens:
            vals, errs = parse_date_series([re.sub(r"\s+", " ", x.strip()) for x in tokens], dayfirst=dayfirst)
            found += [v for i, v in enumerate(vals) if v and i not in errs and 2000 <= v.year <= 2100]
    if len(found) >= 2:
        return min(found), max(found)
    if len(found) == 1:
        return found[0], found[0]
    for t in texts:
        m = _MONTH_YEAR.search(t or "")
        if m:
            mon = datetime.strptime(m.group(1)[:3].title(), "%b").month
            year = int(m.group(2))
            return date(year, mon, 1), date(year, mon, calendar.monthrange(year, mon)[1])
        m = _YEAR_MONTH.search(t or "")
        if m:
            year, mon = int(m.group(1)), int(m.group(2))
            return date(year, mon, 1), date(year, mon, calendar.monthrange(year, mon)[1])
    return None


def preamble_texts(sheet: RawSheet, header_row: int) -> list[str]:
    out = []
    for r in range(min(header_row, HEADER_SCAN_ROWS)):
        out.append(" ".join(str(c) for c in _row_values(sheet, r) if c is not None))
    return out
