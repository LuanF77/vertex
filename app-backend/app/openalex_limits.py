"""Interpretação dos limites e dos créditos reportados pelo OpenAlex."""

from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
import math
from typing import Literal

import httpx2 as httpx
from pydantic import BaseModel


class OpenAlexUsage(BaseModel):
    requests: int = 0
    pages: int = 0
    credits: float | None = None
    credits_complete: bool = True


class OpenAlexWait(BaseModel):
    reason: Literal["new_account", "rate_limit", "temporary"]
    retry_at: str
    retry_after: int
    usage: OpenAlexUsage


def number_header(value: str | None) -> float | None:
    try:
        number = float(value) if value is not None else None
    except ValueError:
        return None
    return number if number is not None and math.isfinite(number) and number >= 0 else None


def record_credits(usage: OpenAlexUsage, response: httpx.Response) -> None:
    credits = number_header(response.headers.get("X-RateLimit-Credits-Used"))
    if credits is None:
        usage.credits_complete = False
    else:
        usage.credits = (usage.credits or 0) + credits


def retry_after_seconds(value: str | None, now: datetime) -> int | None:
    seconds = number_header(value)
    if seconds is not None:
        return max(1, math.ceil(seconds))
    if value:
        try:
            date = parsedate_to_datetime(value)
            if date.tzinfo is None:
                date = date.replace(tzinfo=UTC)
            return max(1, math.ceil((date - now).total_seconds()))
        except (TypeError, ValueError, OverflowError):
            pass
    return None


def limit_reason(response: httpx.Response) -> Literal["daily_budget", "new_account", "rate_limit", "temporary", "unknown"]:
    # Only classify upstream text; never forward it, since it can echo secrets.
    try:
        data = response.json()
    except ValueError:
        data = {}
    if isinstance(data, dict):
        text = " ".join(str(data.get(key, "")) for key in ("code", "error", "message", "detail")).lower()
        code = str(data.get("code", "")).lower()
    else:
        text = ""
        code = ""
    if "daily" in code:
        return "daily_budget"
    if any(term in text for term in ("new_account", "new account", "new-account", "onboarding")):
        return "new_account"
    if any(term in text for term in ("daily", "per day", "per-day", "day budget")):
        return "daily_budget"
    remaining = number_header(response.headers.get("X-RateLimit-Remaining"))
    if remaining == 0 and response.headers.get("X-RateLimit-Reset"):
        return "daily_budget"
    if any(term in text for term in ("per second", "per-second", "rate limit", "rate_limit", "too many requests")):
        return "rate_limit"
    if response.headers.get("Retry-After"):
        return "temporary"
    return "unknown"
