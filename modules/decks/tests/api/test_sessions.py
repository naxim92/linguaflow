"""Session creation, listing, resume and snapshots over HTTP.

api-test-plan.md: API-04, API-05, API-12; CT-05 to CT-09, CT-26.
"""

from __future__ import annotations

import pytest

PREVIOUS_DAY = {"X-Local-Date": "2026-11-30"}


def _filters(session: dict) -> tuple[list[str], list[str]]:
    filters = session["filters"]
    return sorted(filters.get("tags", [])), sorted(filters.get("parts_of_speech", []))


def test_create_session_without_filters_uses_empty_filters(decks):
    """CT-05 / API-04: filters are optional and default to none."""
    session = decks.create_session()

    assert _filters(session) == ([], [])
    assert session["status"] == "active"
    assert session["learning_language"] == "ru"
    assert session["interface_locale"] == "en-US"
    assert session["cefr_level"] == "B1"
    assert session["presented_count"] == 0
    assert session["current_card"] is None


def test_create_session_saves_tag_and_part_of_speech_filters(decks):
    """CT-06: both filter kinds are accepted and saved."""
    created = decks.create_session({"tags": ["home"], "parts_of_speech": ["noun"]})

    assert _filters(created) == (["home"], ["noun"])
    assert _filters(decks.get_session(created["id"])) == (["home"], ["noun"])


def test_sessions_on_same_day_share_one_daily_batch(decks, row_count):
    """CT-07 / API-05: one batch per user, learning language and local date."""
    first = decks.create_session()
    second = decks.create_session({"parts_of_speech": ["verb"]})

    assert first["daily_batch_id"] == second["daily_batch_id"]
    assert row_count("daily_batch") == 1
    assert row_count("practice_session") == 2


def test_another_local_date_gets_another_batch(decks):
    today = decks.create_session()
    yesterday = decks.create_session(headers=PREVIOUS_DAY)

    assert today["daily_batch_id"] != yesterday["daily_batch_id"]


def test_get_session_resumes_with_current_card(decks):
    session = decks.create_session()
    card = decks.reserve_card(session["id"])

    resumed = decks.get_session(session["id"])

    assert resumed["id"] == session["id"]
    assert resumed["presented_count"] == 1
    assert resumed["current_card"]["id"] == card["id"]
    assert resumed["current_card"]["state"] == "awaiting_answer"


def test_list_sessions_filters_by_status_and_today(decks, db_connection):
    """CT-08: only today's sessions with the requested status are listed."""
    active = decks.create_session()
    completed = decks.create_session()
    decks.create_session(headers=PREVIOUS_DAY)
    db_connection.execute(
        "UPDATE decks.practice_session SET status = 'complete', completed_at = now() WHERE id = %s",
        (completed["id"],),
    )

    listed_active = decks.list_sessions(params={"status": "active"})
    listed_all = decks.list_sessions()

    assert [item["id"] for item in listed_active["items"]] == [active["id"]]
    assert {item["id"] for item in listed_all["items"]} == {active["id"], completed["id"]}


def test_list_sessions_rejects_unknown_status(decks):
    """CT-09 / D-017."""
    decks.problem("listSessions", 400, "INVALID_FILTER", params={"status": "unknown"})


@pytest.mark.parametrize(
    "body",
    [
        {"filters": {"levels": ["B1"]}},
        {"filters": {"tags": "home"}},
        {"filters": {"tags": ["home", "home"]}},
        {"filters": {"parts_of_speech": [""]}},
        {"filters": {}, "extra": True},
    ],
    ids=["unknown-filter-property", "tags-not-array", "duplicate-tags", "empty-pos", "unknown-body-property"],
)
def test_create_session_rejects_invalid_body(decks, row_count, body):
    """CT-02 / API-12: body schema violations are 422 VALIDATION_ERROR."""
    decks.problem("createSession", 422, "VALIDATION_ERROR", json=body)

    assert row_count("practice_session") == 0


def test_batch_keeps_cefr_and_session_keeps_locale_after_context_changes(decks, decks_test_data):
    """CT-26 / API-05: CEFR is snapshotted on the batch, locale on the session."""
    original = decks.create_session()
    changed = {"X-CEFR-Level": "A2", "X-Interface-Locale": "sr-Latn"}

    card = decks.reserve_card(original["id"], headers=changed)
    resumed = decks.get_session(original["id"], headers=changed)
    newer = decks.create_session(headers=changed)
    status = decks.daily_batch(headers=changed)

    assert card["interface_locale"] == "en-US"
    assert card["prompt"] in decks_test_data.eligible_item_ids
    assert resumed["interface_locale"] == "en-US"
    assert resumed["cefr_level"] == "B1"
    assert newer["daily_batch_id"] == original["daily_batch_id"]
    assert newer["interface_locale"] == "sr-Latn"
    assert newer["cefr_level"] == "B1"
    assert status["cefr_level"] == "B1"
