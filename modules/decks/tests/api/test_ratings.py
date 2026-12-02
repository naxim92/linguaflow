"""Difficulty ratings over HTTP.

api-test-plan.md: API-10, API-12; CT-21 to CT-23, CT-27 (rating write).
"""

from __future__ import annotations

import uuid

import pytest

ONLY_POEZD = {"tags": ["travel"], "parts_of_speech": ["noun"]}


@pytest.fixture
def card(decks) -> dict:
    return decks.reserve_card(decks.create_session(ONLY_POEZD)["id"])


def _rating_problem(decks, card_id: str, status: int, code: str | None, value) -> dict:
    return decks.problem(
        "setCardDifficultyRating", status, code, path_params={"cardId": card_id}, json={"value": value}
    )


def test_rating_after_assessment_is_recorded(decks, card, row_count):
    decks.answer(card["id"], "train")

    rating = decks.rate(card["id"], 2)

    assert (rating["card_id"], rating["value"]) == (card["id"], 2)
    assert row_count("difficulty_rating") == 1


def test_rating_before_assessment_conflicts(decks, card, row_count):
    """CT-21: no rating or progress event is saved."""
    _rating_problem(decks, card["id"], 409, "CARD_NOT_ASSESSED", 3)

    assert row_count("difficulty_rating") == 0
    assert row_count("answer_assessment") == 0


@pytest.mark.parametrize("value", [0, 6, -1, 2.5, "3", None])
def test_out_of_range_or_non_integer_rating_is_rejected(decks, card, row_count, value):
    """CT-22: ratings are integers 1..5; invalid values change nothing."""
    decks.answer(card["id"], "train")

    _rating_problem(decks, card["id"], 422, "VALIDATION_ERROR", value)

    assert row_count("difficulty_rating") == 0
    assert decks.rate(card["id"], 3)["value"] == 3


def test_same_rating_is_idempotent_and_different_rating_conflicts(decks, card, row_count):
    """CT-23."""
    decks.answer(card["id"], "train")
    first = decks.rate(card["id"], 4)

    repeated = decks.rate(card["id"], 4)
    _rating_problem(decks, card["id"], 409, "RATING_ALREADY_RECORDED", 5)

    assert repeated == first
    assert row_count("difficulty_rating") == 1


def test_rating_unknown_card_is_not_found(decks):
    _rating_problem(decks, str(uuid.uuid4()), 404, "CARD_NOT_FOUND", 3)


def test_unavailable_persistence_does_not_acknowledge_rating(decks, card, unreachable_database, row_count):
    """CT-27: 503 for a rating write; it can be retried afterwards."""
    decks.answer(card["id"], "train")

    with unreachable_database():
        _rating_problem(decks, card["id"], 503, "DEPENDENCY_UNAVAILABLE", 2)

    assert row_count("difficulty_rating") == 0
    assert decks.rate(card["id"], 2)["value"] == 2
