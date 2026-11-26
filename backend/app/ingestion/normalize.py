"""Value normalisation: numbers, currency, dates, booleans and identifiers.

Parsers never guess silently: a non-empty value that cannot be parsed is
returned as an error so it appears in the import error report.
"""
from __future__ import annotations

import math
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

IST = ZoneInfo("Asia/Kolkata")

NULL_TOKENS = {"", "-", "--", "—", "–", "n/a", "na", "nan", "null", "none", "#n/a", "#value!", "nil", "not available", "(not set)"}
_CURRENCY_RE = re.compile(r"(₹|rs\.?|inr|usd|\$|€|eur|£|gbp)", re.IGNORECASE)
_WS_RE = re.compile(r"[\s  ]+")
_TIME_RE = re.compile(r"[T ]\d{1,2}:\d{2}")
_TZ_RE = re.compile(r"(Z|[+-]\d{2}:?\d{2})$")

DAYFIRST_FORMATS = [
    "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d-%m-%y", "%d/%m/%y",
    "%b %d, %Y", "%B %d, %Y", "%d %b %Y", "%d %B %Y", "%d-%b-%Y", "%d-%b-%y", "%d %b, %Y",
    "%b %d %Y", "%Y/%m/%d", "%Y%m%d", "%a, %b %d, %Y", "%A, %B %d, %Y",
]
MONTHFIRST_FORMATS = ["%m/%d/%Y", "%m-%d-%Y", "%m/%d/%y"]


class ParseError(ValueError):
    pass


def is_blank(v) -> bool:
    if v is None:
        return True
    if isinstance(v, float) and math.isnan(v):
        return True
    if v is pd.NaT:
        return True
    if isinstance(v, str) and v.strip().lower() in NULL_TOKENS:
        return True
    try:
        return bool(pd.isna(v)) if not isinstance(v, (str, bytes, list, dict, tuple)) else False
    except (TypeError, ValueError):
        return False


# --------------------------------------------------------------------------- numbers
def parse_number(v) -> float | None:
    if is_blank(v):
        return None
    if isinstance(v, bool):
        return float(v)
    if isinstance(v, (int, float)):
        return float(v)
    s = _WS_RE.sub("", str(v)).strip()
    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative, s = True, s[1:-1]
    s = _CURRENCY_RE.sub("", s)
    if s.endswith("%"):
        s = s[:-1]
    if s.endswith("-") and s[:-1].replace(".", "", 1).replace(",", "").isdigit():
        negative, s = True, s[:-1]
    s = s.replace(",", "")
    if s.startswith("+"):
        s = s[1:]
    if s.lower() in NULL_TOKENS:
        return None
    try:
        val = float(s)
    except ValueError as exc:
        raise ParseError(f"'{v}' is not a valid number") from exc
    if math.isinf(val) or math.isnan(val):
        raise ParseError(f"'{v}' is not a finite number")
    return -val if negative else val


def detect_currency(values) -> str | None:
    for v in values:
        if isinstance(v, str):
            m = _CURRENCY_RE.search(v)
            if m:
                tok = m.group(1).lower()
                return {"₹": "INR", "rs": "INR", "rs.": "INR", "inr": "INR", "$": "USD", "usd": "USD", "€": "EUR", "eur": "EUR", "£": "GBP", "gbp": "GBP"}.get(tok)
    return None


# --------------------------------------------------------------------------- dates
def _excel_serial(n: float) -> date | None:
    if 20000 <= n <= 80000:  # 1954..2119
        return (datetime(1899, 12, 30) + timedelta(days=float(n))).date()
    if 19000101 <= n <= 21001231 and float(n).is_integer():
        try:
            return datetime.strptime(str(int(n)), "%Y%m%d").date()
        except ValueError:
            return None
    return None


def _native_date(v) -> date | None:
    if isinstance(v, pd.Timestamp):
        v = v.to_pydatetime()
    if isinstance(v, datetime):
        if v.tzinfo is not None:
            v = v.astimezone(IST)
        return v.date()
    if isinstance(v, date):
        return v
    return None


def _parse_tz_aware(s: str) -> date | None:
    """Timestamps with a timezone are converted to Asia/Kolkata before taking the date."""
    if not (_TIME_RE.search(s) and _TZ_RE.search(s.strip())):
        return None
    t = s.strip().replace(" +", "+").replace(" -", "-")
    if t.endswith("Z"):
        t = t[:-1] + "+00:00"
    t = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", t)
    try:
        return datetime.fromisoformat(t).astimezone(IST).date()
    except ValueError:
        return None


def _date_part(s: str) -> str:
    m = _TIME_RE.search(s)
    return s[: m.start()].strip() if m else s.strip()


def choose_date_format(values: list[str], formats: list[str]) -> str | None:
    """Pick the format that parses the most values (ties -> earlier = day-first)."""
    best, best_hits = None, 0
    sample = values[:500]
    for fmt in formats:
        hits = 0
        for s in sample:
            try:
                datetime.strptime(s, fmt)
                hits += 1
            except ValueError:
                pass
        if hits > best_hits:
            best, best_hits = fmt, hits
            if hits == len(sample):
                break
    return best


def parse_date_series(values: list, formats: list[str] | None = None, dayfirst: bool = True) -> tuple[list[date | None], dict[int, str]]:
    """Parse a column of dates. Returns (dates, {index: error message})."""
    fmts = list(formats or []) + DAYFIRST_FORMATS + (MONTHFIRST_FORMATS if not dayfirst else [])
    if not dayfirst:
        fmts = list(formats or []) + MONTHFIRST_FORMATS + DAYFIRST_FORMATS
    out: list[date | None] = [None] * len(values)
    errors: dict[int, str] = {}
    pending: dict[int, str] = {}
    for i, v in enumerate(values):
        if is_blank(v):
            continue
        d = _native_date(v)
        if d is not None:
            out[i] = d
            continue
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            d = _excel_serial(float(v))
            if d is None:
                errors[i] = f"'{v}' is not a recognisable date"
            else:
                out[i] = d
            continue
        s = str(v).strip()
        d = _parse_tz_aware(s)
        if d is not None:
            out[i] = d
            continue
        if re.fullmatch(r"\d{5}(\.\d+)?", s):
            d = _excel_serial(float(s))
            if d:
                out[i] = d
                continue
        pending[i] = _date_part(s)
    if pending:
        distinct = list(dict.fromkeys(pending.values()))
        primary = choose_date_format(distinct, fmts)
        cache: dict[str, date | None] = {}
        for i, s in pending.items():
            if s not in cache:
                cache[s] = None
                for fmt in ([primary] if primary else []) + fmts:
                    try:
                        cache[s] = datetime.strptime(s, fmt).date()
                        break
                    except ValueError:
                        continue
            if cache[s] is None:
                errors[i] = f"'{s}' is not a recognisable date"
            else:
                out[i] = cache[s]
    return out, errors


def parse_date(v, dayfirst: bool = True) -> date | None:
    vals, errs = parse_date_series([v], dayfirst=dayfirst)
    if errs:
        raise ParseError(errs[0])
    return vals[0]


# --------------------------------------------------------------------------- other types
TRUE_TOKENS = {"true", "yes", "y", "1", "out of stock", "oos", "unavailable", "inactive"}
FALSE_TOKENS = {"false", "no", "n", "0", "in stock", "available", "active"}


def parse_bool(v) -> bool | None:
    if is_blank(v):
        return None
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    s = str(v).strip().lower()
    if s in TRUE_TOKENS:
        return True
    if s in FALSE_TOKENS:
        return False
    raise ParseError(f"'{v}' is not a yes/no value")


def parse_str(v) -> str | None:
    if is_blank(v):
        return None
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    s = str(v).strip()
    # strip Excel text-forcing prefixes such as ="12345"
    if s.startswith('="') and s.endswith('"'):
        s = s[2:-1]
    return s or None


def parse_value(v, vtype: str):
    if vtype in ("number", "money", "int", "percent"):
        n = parse_number(v)
        return n
    if vtype == "bool":
        return parse_bool(v)
    if vtype == "date":
        return parse_date(v)
    return parse_str(v)
