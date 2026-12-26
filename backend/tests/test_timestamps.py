from app.services.timeutil import fmt_ts, parse_ts


def test_parse_formats():
    assert parse_ts("01:02") == 62
    assert parse_ts("1:01:01") == 3661
    assert parse_ts("12.5") == 12.5
    assert parse_ts(None) == 0 and parse_ts("garbage") == 0 and parse_ts("-5") == 0


def test_format_roundtrip():
    assert fmt_ts(62) == "01:02"
    assert fmt_ts(3661) == "1:01:01"
    assert parse_ts(fmt_ts(754)) == 754
