from datetime import date, datetime, timezone

import pytest

from app.ingestion.normalize import ParseError, parse_bool, parse_date_series, parse_number, parse_str


@pytest.mark.parametrize("raw,expected", [
    ("₹1,23,456.50", 123456.5), ("Rs. 1,200", 1200.0), ("INR 99", 99.0), ("(250.00)", -250.0), ("12.5%", 12.5),
    ("1,234", 1234.0), (" 42 ", 42.0), (17, 17.0), (3.5, 3.5), ("-", None), ("", None), ("N/A", None), (None, None), ("--", None),
    ("+5", 5.0), ("100-", -100.0),
])
def test_parse_number(raw, expected):
    assert parse_number(raw) == expected


def test_parse_number_rejects_text():
    with pytest.raises(ParseError):
        parse_number("abc")


def test_dates_dayfirst_and_formats():
    vals, errs = parse_date_series(["05/10/2026", "31/10/2026", "2026-10-07", "Oct 08, 2026", "09-Oct-2026", 46302, None, "garbage"])
    assert vals[:6] == [date(2026, 10, 5), date(2026, 10, 31), date(2026, 10, 7), date(2026, 10, 8), date(2026, 10, 9), date(2026, 10, 7)]
    assert vals[6] is None and 7 in errs


def test_dates_month_first_when_configured():
    vals, _ = parse_date_series(["10/05/2026", "10/31/2026"], dayfirst=False)
    assert vals == [date(2026, 10, 5), date(2026, 10, 31)]


def test_timezone_aware_timestamps_convert_to_ist():
    vals, errs = parse_date_series(["2026-10-05 20:00:00 +0000", "2026-10-05T20:00:00Z", "2026-10-05 14:22:01 +0530",
                                    datetime(2026, 10, 5, 20, 0, tzinfo=timezone.utc)])
    assert not errs
    assert vals == [date(2026, 10, 6), date(2026, 10, 6), date(2026, 10, 5), date(2026, 10, 6)]


def test_bool_and_str():
    assert parse_bool("Out of stock") is True and parse_bool("no") is False and parse_bool("") is None
    assert parse_str(123456.0) == "123456" and parse_str('="00123"') == "00123" and parse_str("  ") is None
