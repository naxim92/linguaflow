"""Trusted learner context supplied by the hosting application in headers.

Missing or malformed values are rejected with ``400 INVALID_CONTEXT`` before
any persistence is touched. ``X-User-Id`` is trusted as injected by the
hosting application's gateway; Decks does not authenticate it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import Request

from decks_api.problems import FieldError, invalid_context

CEFR_LEVELS = ("A1", "A2", "B1", "B2", "C1", "C2")

# BCP 47 shape check (language subtag followed by subtags), length 2..35.
_LANGUAGE_TAG = re.compile(r"[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*")
_LOCAL_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


@dataclass(frozen=True)
class RequestContext:
    user_id: str
    learning_language: str
    interface_locale: str
    cefr_level: str
    timezone: str
    zone: ZoneInfo
    local_date: date


def _required(request: Request, name: str, errors: list[FieldError]) -> str | None:
    value = request.headers.get(name)
    if value is None:
        errors.append(FieldError(name, "missing", f"{name} header is required."))
    return value


def _language_tag(name: str, value: str | None, errors: list[FieldError]) -> None:
    if value is not None and not (2 <= len(value) <= 35 and _LANGUAGE_TAG.fullmatch(value)):
        errors.append(FieldError(name, "invalid", f"{name} must be a BCP 47 language tag."))


def _zone(value: str | None, errors: list[FieldError]) -> ZoneInfo | None:
    if value is None:
        return None
    if not 1 <= len(value) <= 255:
        errors.append(FieldError("X-Device-Timezone", "invalid", "X-Device-Timezone must be an IANA timezone ID."))
        return None
    try:
        return ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        errors.append(FieldError("X-Device-Timezone", "invalid", "X-Device-Timezone must be an IANA timezone ID."))
        return None


def _local_date(value: str | None, errors: list[FieldError]) -> date | None:
    if value is None:
        return None
    if _LOCAL_DATE.fullmatch(value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    errors.append(FieldError("X-Local-Date", "invalid", "X-Local-Date must be a calendar date in YYYY-MM-DD format."))
    return None


def get_request_context(request: Request) -> RequestContext:
    """Parse and validate the common context headers of every Decks operation."""
    errors: list[FieldError] = []
    user_id = _required(request, "X-User-Id", errors)
    learning_language = _required(request, "X-Learning-Language", errors)
    interface_locale = _required(request, "X-Interface-Locale", errors)
    cefr_level = _required(request, "X-CEFR-Level", errors)
    timezone = _required(request, "X-Device-Timezone", errors)
    local_date_value = _required(request, "X-Local-Date", errors)

    if user_id is not None and not 1 <= len(user_id) <= 200:
        errors.append(FieldError("X-User-Id", "invalid", "X-User-Id must be 1 to 200 characters."))
    _language_tag("X-Learning-Language", learning_language, errors)
    _language_tag("X-Interface-Locale", interface_locale, errors)
    if cefr_level is not None and cefr_level not in CEFR_LEVELS:
        errors.append(FieldError("X-CEFR-Level", "invalid", "X-CEFR-Level must be one of A1, A2, B1, B2, C1, C2."))
    zone = _zone(timezone, errors)
    local_date = _local_date(local_date_value, errors)

    if errors:
        raise invalid_context(errors)
    assert user_id and learning_language and interface_locale and cefr_level and timezone
    assert zone is not None and local_date is not None
    return RequestContext(
        user_id=user_id,
        learning_language=learning_language,
        interface_locale=interface_locale,
        cefr_level=cefr_level,
        timezone=timezone,
        zone=zone,
        local_date=local_date,
    )


def get_idempotency_key(request: Request) -> str:
    """The required ``Idempotency-Key`` header of answer submissions (1..200 chars)."""
    key = request.headers.get("Idempotency-Key")
    if key is None:
        raise invalid_context([FieldError("Idempotency-Key", "missing", "Idempotency-Key header is required.")])
    if not 1 <= len(key) <= 200:
        raise invalid_context([FieldError("Idempotency-Key", "invalid", "Idempotency-Key must be 1 to 200 characters.")])
    return key
