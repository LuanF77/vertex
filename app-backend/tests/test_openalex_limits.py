from datetime import UTC, datetime

import httpx2 as httpx
import pytest

from app.openalex_limits import OpenAlexUsage, limit_reason, record_credits, retry_after_seconds


@pytest.mark.parametrize("header, expected", [
    ("120", 120), ("2.2", 3), ("0", 1), (None, None), ("bad", None),
    ("-1", None), ("NaN", None), ("Infinity", None),
    ("Mon, 16 Nov 2026 12:00:30 GMT", 30),
    ("Mon, 16 Nov 2026 11:00:00 GMT", 1),
])
def test_retry_after_supports_seconds_and_http_date(header, expected):
    assert retry_after_seconds(header, datetime(2026, 11, 16, 12, 0, tzinfo=UTC)) == expected


@pytest.mark.parametrize("body, headers, expected", [
    ({"code": "daily_budget_exceeded"}, {}, "daily_budget"),
    ({"code": "daily_budget_exceeded", "message": "New accounts have additional pacing"}, {}, "daily_budget"),
    ({"message": "Daily budget exhausted, resets in five minutes"}, {}, "daily_budget"),
    ({"message": "New account daily budget pace: wait five minutes"}, {}, "new_account"),
    ({"message": "Rate limit exceeded"}, {}, "rate_limit"),
    ({}, {"Retry-After": "300"}, "temporary"),
    ({}, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1794873600"}, "daily_budget"),
    ({}, {}, "unknown"),
])
def test_limit_classification_does_not_guess_all_429_are_daily(body, headers, expected):
    assert limit_reason(httpx.Response(429, json=body, headers=headers)) == expected


def test_usage_sums_only_reported_credits_and_marks_missing_data():
    usage = OpenAlexUsage()
    record_credits(usage, httpx.Response(200, headers={"X-RateLimit-Credits-Used": "10"}))
    record_credits(usage, httpx.Response(429, headers={"X-RateLimit-Credits-Used": "0"}))
    record_credits(usage, httpx.Response(200))
    record_credits(usage, httpx.Response(200, headers={"X-RateLimit-Credits-Used": "NaN"}))
    assert usage.credits == 10
    assert usage.credits_complete is False
