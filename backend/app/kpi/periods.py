"""Reporting periods, comparison periods and time buckets (Asia/Kolkata, Indian FY)."""
from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

PRESETS = [
    "today", "yesterday", "last_7_days", "last_30_days", "last_90_days", "this_week", "last_week",
    "month_to_date", "last_month", "quarter_to_date", "last_quarter", "year_to_date", "fiscal_year_to_date",
    "last_fiscal_year", "last_calendar_year", "custom",
]
GRAINS = ["day", "week", "month", "quarter", "year"]


def today_ist(tz: str = "Asia/Kolkata") -> date:
    return datetime.now(ZoneInfo(tz)).date()


def month_end(d: date) -> date:
    return date(d.year, d.month, calendar.monthrange(d.year, d.month)[1])


def add_months(d: date, n: int) -> date:
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def fiscal_year_start(d: date, start_month: int = 4) -> date:
    y = d.year if d.month >= start_month else d.year - 1
    return date(y, start_month, 1)


def quarter_start(d: date, fiscal: bool = True, start_month: int = 4) -> date:
    base = start_month if fiscal else 1
    offset = (d.month - base) % 12
    q_offset = offset - offset % 3
    return add_months(date(d.year, d.month, 1), -(offset - q_offset))


def resolve_period(preset: str, start: date | None = None, end: date | None = None, today: date | None = None,
                   fy_start_month: int = 4) -> tuple[date, date]:
    t = today or today_ist()
    if preset == "custom":
        if not (start and end):
            raise ValueError("custom period requires start and end")
        return (start, end) if start <= end else (end, start)
    if preset == "today":
        return t, t
    if preset == "yesterday":
        y = t - timedelta(days=1)
        return y, y
    if preset in ("last_7_days", "last_30_days", "last_90_days"):
        n = int(preset.split("_")[1])
        return t - timedelta(days=n - 1), t
    if preset == "this_week":
        return t - timedelta(days=t.weekday()), t
    if preset == "last_week":
        s = t - timedelta(days=t.weekday() + 7)
        return s, s + timedelta(days=6)
    if preset == "month_to_date":
        return date(t.year, t.month, 1), t
    if preset == "last_month":
        s = add_months(date(t.year, t.month, 1), -1)
        return s, month_end(s)
    if preset == "quarter_to_date":
        return quarter_start(t, True, fy_start_month), t
    if preset == "last_quarter":
        qs = add_months(quarter_start(t, True, fy_start_month), -3)
        return qs, add_months(qs, 3) - timedelta(days=1)
    if preset == "year_to_date":
        return date(t.year, 1, 1), t
    if preset == "fiscal_year_to_date":
        return fiscal_year_start(t, fy_start_month), t
    if preset == "last_fiscal_year":
        s = date(fiscal_year_start(t, fy_start_month).year - 1, fy_start_month, 1)
        return s, date(s.year + 1, fy_start_month, 1) - timedelta(days=1)
    if preset == "last_calendar_year":
        return date(t.year - 1, 1, 1), date(t.year - 1, 12, 31)
    raise ValueError(f"Unknown period preset '{preset}'")


def comparison_period(start: date, end: date, mode: str = "previous_period") -> tuple[date, date]:
    """previous_period: same length immediately before (whole calendar months
    compare to the previous whole month(s)). previous_month: same dates one
    month earlier (e.g. MTD vs same days last month). previous_year: same
    dates last year."""
    if mode == "previous_year":
        def back(d: date) -> date:
            return d.replace(year=d.year - 1) if not (d.month == 2 and d.day == 29) else date(d.year - 1, 2, 28)
        return back(start), back(end)
    if start.day == 1 and end == month_end(end):
        months = (end.year - start.year) * 12 + end.month - start.month + 1
        ps = add_months(start, -months)
        return ps, start - timedelta(days=1)
    if mode == "previous_month":
        # e.g. month-to-date vs the same days of the previous month
        ps = add_months(start, -1)
        return ps, min(add_months(end, -1), month_end(ps)) if end >= start else ps
    n = (end - start).days + 1
    return start - timedelta(days=n), start - timedelta(days=1)


def bucket_start(d: date, grain: str, fy_start_month: int = 4, fiscal: bool = True) -> date:
    if grain == "day":
        return d
    if grain == "week":
        return d - timedelta(days=d.weekday())
    if grain == "month":
        return date(d.year, d.month, 1)
    if grain == "quarter":
        return quarter_start(d, fiscal, fy_start_month)
    if grain == "year":
        return fiscal_year_start(d, fy_start_month) if fiscal else date(d.year, 1, 1)
    raise ValueError(grain)


def bucket_label(start: date, grain: str, fy_start_month: int = 4, fiscal: bool = True) -> str:
    if grain == "day":
        return start.isoformat()
    if grain == "week":
        iso = start.isocalendar()
        return f"{iso[0]}-W{iso[1]:02d}"
    if grain == "month":
        return start.strftime("%b %Y")
    if grain == "quarter":
        if fiscal:
            fy = fiscal_year_start(start, fy_start_month)
            q = ((start.month - fy_start_month) % 12) // 3 + 1
            return f"FY{(fy.year + 1) % 100:02d} Q{q}"
        return f"{start.year} Q{(start.month - 1) // 3 + 1}"
    if grain == "year":
        return f"FY{start.year}-{(start.year + 1) % 100:02d}" if fiscal else str(start.year)
    raise ValueError(grain)


def auto_grain(start: date, end: date) -> str:
    days = (end - start).days + 1
    if days <= 62:
        return "day"
    if days <= 200:
        return "week"
    if days <= 800:
        return "month"
    return "quarter"
