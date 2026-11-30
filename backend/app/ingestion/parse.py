"""Apply a report template to a raw sheet: map, parse, derive, validate, key.

Output is a :class:`ParsedReport` containing standardised records (one dict per
source row, with ``_row`` = spreadsheet row number) plus every error, warning
and skipped row with its reason. Nothing is silently discarded.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date

from .datasets import DATE_FIELD, FIELDS
NO_DATA_RE = re.compile(r"^\s*(no (data|results|records)( available| found| to display)?|there is no data)\b", re.IGNORECASE)

from .normalize import ParseError, detect_currency, is_blank, parse_bool, parse_date_series, parse_number, parse_str
from .processors import ParseContext, get_processor
from .readers import RawSheet
from .templates import TemplateDef, detect_period, match_columns, norm_header, preamble_texts, score_template

NON_NEGATIVE = {"impressions", "clicks", "attributed_orders", "attributed_units", "sessions", "new_to_brand_orders"}
INTERNAL = {"_row"}


@dataclass
class ParsedReport:
    template: TemplateDef
    header_row: int
    headers: list[str]
    column_map: dict[str, str]  # field -> header text
    unmapped_columns: list[str]
    records: list[dict] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)
    report_issues: list[str] = field(default_factory=list)  # blocking, report-level problems
    no_data_message: str | None = None  # e.g. Meta's "No data available." line
    period: tuple[date, date] | None = None
    period_source: str | None = None
    skipped_rows: int = 0
    data_rows: int = 0

    @property
    def row_errors(self) -> list[dict]:
        return [e for e in self.errors if e["severity"] == "error"]

    @property
    def warnings(self) -> list[dict]:
        return [e for e in self.errors if e["severity"] == "warning"]


def make_record_key(dataset: str, source: str, granularity: str, rec: dict, key_fields: list[str], include_period: bool) -> str | None:
    parts = [dataset, source, granularity]
    any_value = False
    for kf in key_fields:
        val = None
        for alt in kf.split("|"):
            if not is_blank(rec.get(alt)):
                val = rec.get(alt)
                break
        if val is not None:
            any_value = True
        parts.append("" if val is None else str(val).strip().lower())
    if include_period:
        parts += [str(rec.get("period_start")), str(rec.get("period_end"))]
        any_value = any_value or rec.get("period_start") is not None
    if not any_value:
        return None
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()


def hash_customer(value: str, salt: str) -> str:
    return hashlib.sha256(f"{salt}:{value.strip().lower()}".encode()).hexdigest()


def parse_sheet(
    sheet: RawSheet,
    template: TemplateDef,
    *,
    header_row: int | None = None,
    column_overrides: dict[str, str | None] | None = None,
    period_override: tuple[date, date] | None = None,
    fx_rates: dict[str, float] | None = None,
    customer_hash_salt: str = "",
    default_currency: str = "INR",
) -> ParsedReport:
    grid = sheet.grid
    if header_row is None:
        header_row = score_template(sheet, template).header_row
    raw_headers = grid.iloc[header_row].tolist() if len(grid) else []
    headers = ["" if h is None else str(h).strip() for h in raw_headers]
    idx_map = match_columns(headers, template)
    if column_overrides:
        lookup = {h: i for i, h in enumerate(headers)}
        for f, h in column_overrides.items():
            if f not in FIELDS[template.dataset]:
                continue
            if h is None or h == "":
                idx_map.pop(f, None)
            elif h in lookup:
                idx_map[f] = lookup[h]
    column_map = {f: headers[i] for f, i in idx_map.items()}
    used = set(idx_map.values())
    unmapped = [h for i, h in enumerate(headers) if h and i not in used]

    rep = ParsedReport(template, header_row, headers, column_map, unmapped)
    ctx = ParseContext(template, sheet.file.archive_path, sheet.sheet_name, headers=column_map, customer_hash_salt=customer_hash_salt)
    fields = FIELDS[template.dataset]
    opts = template.options

    missing_req = [f for f in template.required_fields if f not in idx_map and f not in template.constants]
    if missing_req:
        rep.report_issues.append("Required columns not found: " + ", ".join(fields[f]["label"] for f in missing_req))
        return rep

    # ---- collect data rows
    skip_res = [re.compile(p, re.IGNORECASE) for p in opts.skip_row_patterns]
    header_norm = [norm_header(h) for h in headers]
    rows: list[tuple[int, list]] = []
    for r in range(header_row + 1, len(grid)):
        vals = grid.iloc[r].tolist()
        excel_row = r + 1
        if all(is_blank(v) for v in vals):
            continue
        first = next((str(v).strip() for v in vals if not is_blank(v)), "")
        if sum(not is_blank(v) for v in vals) == 1 and NO_DATA_RE.match(first):
            rep.no_data_message = first  # the platform says there is nothing for this period
            continue
        if any(rx.search(first) for rx in skip_res):
            rep.skipped_rows += 1
            ctx.error(excel_row, "Summary/total row skipped (not a data record)", raw=first, severity="skipped")
            continue
        if [norm_header(v) for v in vals[: len(header_norm)]] == header_norm:
            rep.skipped_rows += 1
            ctx.error(excel_row, "Repeated header row skipped", severity="skipped")
            continue
        rows.append((excel_row, vals))
    rep.data_rows = len(rows)

    # ---- parse mapped columns
    records: list[dict] = [{"_row": er} for er, _ in rows]
    bad_rows: set[int] = set()
    for f, ci in idx_map.items():
        spec = template.columns.get(f)
        vtype = fields[f]["type"]
        col = [vals[ci] if ci < len(vals) else None for _, vals in rows]
        if vtype == "date":
            fmts = (spec.date_formats if spec and spec.date_formats else []) + opts.date_formats
            parsed, errs = parse_date_series(col, fmts, opts.dayfirst)
            for i, msg in errs.items():
                ctx.error(rows[i][0], msg, column=headers[ci], raw=col[i])
                bad_rows.add(i)
            for i, v in enumerate(parsed):
                records[i][f] = v
            continue
        for i, v in enumerate(col):
            try:
                if vtype in ("number", "money"):
                    out = parse_number(v)
                    if out is not None and spec and spec.transform == "negate":
                        out = -out
                    elif out is not None and spec and spec.transform == "abs":
                        out = abs(out)
                elif vtype == "bool":
                    out = parse_bool(v)
                else:
                    out = parse_str(v)
            except ParseError as exc:
                ctx.error(rows[i][0], str(exc), column=headers[ci], raw=v)
                bad_rows.add(i)
                out = None
            records[i][f] = out

    # ---- currency detection from headers / values when not mapped
    if "currency" not in idx_map and "currency" in fields:
        detected = None
        for f, ci in idx_map.items():
            if fields[f]["type"] == "money":
                hn = norm_header(headers[ci])
                if re.search(r"\binr\b", hn):
                    detected = "INR"
                elif re.search(r"\busd\b", hn):
                    detected = "USD"
                if detected:
                    break
                detected = detect_currency([vals[ci] for _, vals in rows[:50] if ci < len(vals)])
                if detected:
                    break
        for rec in records:
            rec.setdefault("currency", None)
            if not rec["currency"]:
                rec["currency"] = template.constants.get("currency") or detected or default_currency

    # ---- constants (defaults when the report has no value)
    for rec in records:
        for k, v in template.constants.items():
            if is_blank(rec.get(k)):
                rec[k] = v

    # ---- privacy: hash customer reference, never keep raw
    for rec in records:
        ref = rec.pop("customer_ref", None)
        if template.dataset == "sales_performance":
            rec["customer_hash"] = hash_customer(ref, customer_hash_salt) if ref else rec.get("customer_hash")

    # ---- order-line reports without an orders column: count each order once
    if template.granularity == "order_line" and "orders" not in idx_map and "orders" not in template.constants:
        seen_orders: set = set()
        for rec in records:
            oid = rec.get("order_id")
            if oid is not None:
                rec["orders"] = 0 if oid in seen_orders else 1
                seen_orders.add(oid)

    # ---- platform-specific processor
    raw_rows = [{header_norm[i]: (vals[i] if i < len(vals) else None) for i in range(len(header_norm)) if header_norm[i]} for _, vals in rows]
    records = get_processor(template.processor or template.source_platform).transform(records, raw_rows, ctx)

    # ---- period handling
    date_field = DATE_FIELD[template.dataset]
    detected = detect_period(preamble_texts(sheet, header_row) + [sheet.file.archive_path, sheet.sheet_name or ""], opts.dayfirst)
    period = period_override or detected
    rep.period_source = "manual" if period_override else ("detected" if detected else None)
    needs_period = False
    for i, rec in enumerate(records):
        if i in bad_rows:
            continue
        d = rec.get(date_field)
        ps, pe = rec.get("period_start"), rec.get("period_end")
        if d is not None:
            rec["period_start"] = rec["period_end"] = d
        elif date_field in column_map and not (ps or pe):
            ctx.error(rec["_row"], "Missing date", column=column_map.get(date_field))
            bad_rows.add(i)
            continue
        elif template.date_mode in ("range", "snapshot") and (ps or pe):
            rec["period_start"], rec["period_end"] = ps or pe, pe or ps
            rec[date_field] = rec["period_start"] if template.date_mode == "range" else rec["period_end"]
        elif template.date_mode in ("range", "snapshot") and period:
            if template.date_mode == "snapshot":
                rec["period_start"] = rec["period_end"] = rec[date_field] = period[1]
            else:
                rec["period_start"], rec["period_end"] = period
                rec[date_field] = period[0]
        elif template.date_mode in ("range", "snapshot"):
            needs_period = True
        elif i not in bad_rows:
            ctx.error(rec["_row"], "Missing date", column=column_map.get(date_field))
            bad_rows.add(i)
        if rec.get("period_start") and rec.get("period_end") and rec["period_start"] > rec["period_end"]:
            ctx.error(rec["_row"], "Period start is after period end")
            bad_rows.add(i)
        rec["is_daily"] = bool(rec.get("period_start")) and rec.get("period_start") == rec.get("period_end")
    if needs_period:
        rep.report_issues.append("Report period could not be detected. Set the report start and end dates before importing.")

    # ---- derivations
    if template.dataset == "sales_performance":
        for rec in records:
            if opts.derive_gross_from_unit_price and rec.get("gross_sales") is None and rec.get("unit_price") is not None and rec.get("units_sold") is not None:
                rec["gross_sales"] = round(rec["unit_price"] * rec["units_sold"], 4)
            if opts.derive_net_sales and rec.get("net_sales") is None and rec.get("gross_sales") is not None:
                rec["net_sales"] = round(rec["gross_sales"] - (rec.get("discounts") or 0) - (rec.get("refunds") or 0), 4)
            rec.pop("unit_price", None)
    if template.dataset == "inventory_snapshots":
        for rec in records:
            if rec.get("out_of_stock") is None and rec.get("available_qty") is not None:
                rec["out_of_stock"] = rec["available_qty"] <= 0

    # ---- currency conversion to INR
    money_fields = [f for f, s in fields.items() if s["type"] == "money"]
    rates = {k.upper(): v for k, v in (fx_rates or {}).items()}
    for i, rec in enumerate(records):
        cur = (rec.get("currency") or default_currency).upper()
        rec["currency"] = cur
        if cur != default_currency:
            rate = rates.get(cur)
            if not rate:
                ctx.error(rec["_row"], f"Currency {cur} has no configured conversion rate to {default_currency} (Settings → Currency)")
                bad_rows.add(i)
                continue
            for mf in money_fields:
                if rec.get(mf) is not None:
                    rec[mf] = round(rec[mf] * rate, 4)
            rec["currency"] = default_currency

    # ---- validation
    for i, rec in enumerate(records):
        if i in bad_rows:
            continue
        for f in template.required_fields:
            if is_blank(rec.get(f)):
                ctx.error(rec["_row"], f"Missing required value: {fields[f]['label']}", column=column_map.get(f))
                bad_rows.add(i)
                break
        else:
            for f in NON_NEGATIVE:
                if rec.get(f) is not None and rec[f] < 0:
                    ctx.error(rec["_row"], f"{fields[f]['label']} cannot be negative", column=column_map.get(f), raw=rec[f])
                    bad_rows.add(i)
                    break
        if i not in bad_rows and template.dataset == "ad_performance":
            imp, clk = rec.get("impressions"), rec.get("clicks")
            if imp is not None and clk is not None and clk > imp > 0:
                ctx.error(rec["_row"], "Clicks exceed impressions — please verify the source data", severity="warning")
            if all(rec.get(m) is None for m in ("impressions", "clicks", "spend", "attributed_revenue", "attributed_orders")):
                ctx.error(rec["_row"], "Row has no performance metrics", severity="skipped")
                rep.skipped_rows += 1
                bad_rows.add(i)

    # ---- keys and in-file duplicates
    seen: dict[str, int] = {}
    good: list[dict] = []
    for i, rec in enumerate(records):
        if i in bad_rows or needs_period:
            continue
        key = make_record_key(template.dataset, template.source_platform, template.granularity, rec, template.key_fields, opts.key_includes_period)
        if key is None:
            ctx.error(rec["_row"], "Cannot build a unique record key (all key columns are empty)")
            continue
        rec["record_key"] = key
        if key in seen:
            prev = good[seen[key]]
            if opts.aggregate_duplicate_keys:
                for f, spec in fields.items():
                    if spec["type"] in ("number", "money") and rec.get(f) is not None:
                        prev[f] = (prev.get(f) or 0) + rec[f]
                ctx.error(rec["_row"], f"Aggregated into row {prev['_row']} (same key)", severity="warning")
                continue
            same = all(prev.get(k) == rec.get(k) for k in rec if k not in INTERNAL)
            if same:
                ctx.error(rec["_row"], f"Exact duplicate of row {prev['_row']} in the same file", severity="skipped")
                rep.skipped_rows += 1
            else:
                ctx.error(rec["_row"], f"Conflicting duplicate of row {prev['_row']} (same key, different values). Check the template key fields.")
            continue
        seen[key] = len(good)
        good.append(rec)

    rep.records = good
    rep.errors = ctx.errors
    rep.skipped_rows = sum(1 for e in ctx.errors if e["severity"] == "skipped")
    if period:
        rep.period = period
    dates = [r["period_start"] for r in good if r.get("period_start")] + [r["period_end"] for r in good if r.get("period_end")]
    if dates:
        rep.period = (min(dates), max(dates))
    return rep
