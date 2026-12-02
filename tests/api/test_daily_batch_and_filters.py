"""Daily allowance, filter lookup and request-context validation over HTTP.

api-test-plan.md: API-01, API-03, API-12; CT-03, CT-04.
"""

from __future__ import annotations

import pytest


def test_daily_batch_without_batch_reports_configured_quota_and_creates_nothing(decks, row_count):
    """CT-03 / API-03: reading status is read-only and reports the empty day."""
    for _ in range(2):
        status = decks.daily_batch()

        assert status == {
            "batch_id": None,
            "batch_date": "2026-12-01",
            "timezone": "Europe/Belgrade",
            "learning_language": "ru",
            "cefr_level": None,
            "quota_limit": 3,
            "presented_count": 0,
            "remaining_count": 3,
        }
        assert row_count("daily_batch") == 0


def test_daily_batch_reports_existing_batch(decks):
    session = decks.create_session()

    status = decks.daily_batch()

    assert status["batch_id"] == session["daily_batch_id"]
    assert status["cefr_level"] == "B1"
    assert (status["quota_limit"], status["presented_count"], status["remaining_count"]) == (3, 0, 3)


def test_daily_batch_counts_presented_words(decks):
    session = decks.create_session()
    decks.reserve_card(session["id"])

    status = decks.daily_batch()

    assert (status["presented_count"], status["remaining_count"]) == (1, 2)


def test_filters_list_unique_tags_and_parts_of_speech_for_context(decks):
    """CT-04: values come from active content of the language/CEFR context."""
    available = decks.filters()

    assert sorted(available["tags"]) == ["home", "travel"]
    assert sorted(available["parts_of_speech"]) == ["noun", "verb"]


@pytest.mark.parametrize(
    ("header", "value"),
    [
        ("X-CEFR-Level", "Z9"),
        ("X-CEFR-Level", "b1"),
        ("X-Local-Date", "2026-02-30"),
        ("X-Local-Date", "01.12.2026"),
        ("X-Device-Timezone", "Mars/Olympus_Mons"),
        ("X-Learning-Language", "r"),
    ],
)
def test_malformed_context_header_is_rejected(decks, row_count, header, value):
    """API-12: malformed context is 400 INVALID_CONTEXT and changes nothing."""
    decks.problem("getCurrentDailyBatch", 400, "INVALID_CONTEXT", headers={header: value})
    decks.problem("createSession", 400, "INVALID_CONTEXT", json={}, headers={header: value})

    assert row_count("daily_batch") == 0
    assert row_count("practice_session") == 0


@pytest.mark.parametrize(
    "header",
    ["X-Learning-Language", "X-Interface-Locale", "X-CEFR-Level", "X-Device-Timezone", "X-Local-Date"],
)
def test_missing_context_header_is_rejected(decks, row_count, header):
    """Spec failure behavior: missing global context is 400 INVALID_CONTEXT."""
    del decks.client.headers[header]

    decks.problem("getCurrentDailyBatch", 400, "INVALID_CONTEXT")
    decks.problem("createSession", 400, "INVALID_CONTEXT", json={})

    assert row_count("daily_batch") == 0
