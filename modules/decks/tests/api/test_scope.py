"""Trusted user and learning-language scoping over HTTP.

api-test-plan.md: API-02; CT-28.
"""

from __future__ import annotations

import uuid

import pytest

OTHER_USER = {"X-User-Id": "test-user-2"}
OTHER_LANGUAGE = {"X-Learning-Language": "sr-Latn"}


@pytest.fixture
def owned(decks) -> tuple[dict, dict]:
    """A session and an assessed card of test-user-1 in ``ru``."""
    session = decks.create_session()
    card = decks.reserve_card(session["id"])
    decks.answer(card["id"], "wrong")
    return session, card


@pytest.mark.parametrize("scope", [OTHER_USER, OTHER_LANGUAGE], ids=["other-user", "other-language"])
def test_resources_outside_caller_scope_are_not_found(decks, owned, row_count, scope):
    """CT-28: 404 in the caller's scope; nothing is disclosed or changed."""
    session, card = owned
    session_path = {"sessionId": session["id"]}
    card_path = {"cardId": card["id"]}

    decks.problem("getSession", 404, "SESSION_NOT_FOUND", path_params=session_path, headers=scope)
    decks.problem("reserveNextCard", 404, "SESSION_NOT_FOUND", path_params=session_path, headers=scope)
    decks.problem(
        "submitAnswer",
        404,
        "CARD_NOT_FOUND",
        path_params=card_path,
        json={"answer": "wrong"},
        headers={**scope, "Idempotency-Key": str(uuid.uuid4())},
    )
    decks.problem(
        "setCardDifficultyRating", 404, "CARD_NOT_FOUND", path_params=card_path, json={"value": 3}, headers=scope
    )

    assert decks.list_sessions(headers=scope)["items"] == []
    assert row_count("card_presentation") == 1
    assert row_count("difficulty_rating") == 0


def test_other_user_has_separate_batch_and_progress(decks, owned):
    status = decks.daily_batch(headers=OTHER_USER)
    progress = decks.progress("day", headers=OTHER_USER)

    assert (status["batch_id"], status["presented_count"], status["remaining_count"]) == (None, 0, 3)
    assert progress["attempts"] == 0


def test_unknown_session_is_not_found(decks):
    decks.problem("getSession", 404, "SESSION_NOT_FOUND", path_params={"sessionId": str(uuid.uuid4())})
