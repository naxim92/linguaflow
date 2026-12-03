"""Unit tests for Decks domain policies (no HTTP, no database).

api-test-plan.md: API-08 (answer evaluation), API-11 (period boundaries),
API-13 (review priority and weighted selection, D-018).
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

pytest.importorskip("fastapi", reason="Decks backend dependencies not installed")

from decks_api.domain.assessment import AcceptedAnswer, assess_answer, levenshtein  # noqa: E402
from decks_api.domain.periods import period_bounds  # noqa: E402
from decks_api.domain.priority import (  # noqa: E402
    LatestResult,
    choose_weighted,
    priority_score,
    selection_weight,
)

pytestmark = pytest.mark.unit


# --- API-13: review priority -------------------------------------------------


@pytest.mark.parametrize(
    ("latest", "expected"),
    [
        (None, 0.5),
        (LatestResult("exact", None), 0.7 * 0 + 0.3 * 0.5),
        (LatestResult("near", None), 0.7 * 0.5 + 0.3 * 0.5),
        (LatestResult("incorrect", None), 0.7 * 1 + 0.3 * 0.5),
        (LatestResult("exact", 1), 0.0),
        (LatestResult("incorrect", 5), 1.0),
        (LatestResult("near", 3), 0.7 * 0.5 + 0.3 * 0.5),
        (LatestResult("exact", 4), 0.3 * 0.75),
    ],
)
def test_priority_score_formula(latest, expected):
    assert priority_score(latest) == pytest.approx(expected)


def test_selection_weight_ranges_from_one_to_ten():
    assert selection_weight(LatestResult("exact", 1)) == pytest.approx(1)
    assert selection_weight(LatestResult("incorrect", 5)) == pytest.approx(10)
    assert selection_weight(None) == pytest.approx(5.5)


def test_weighted_draw_is_proportional_to_selection_weight():
    """weights: easy=1, unseen=5.5, hard=10 (total 16.5)."""
    candidates = ["easy", "unseen", "hard"]
    latest = {"easy": LatestResult("exact", 1), "hard": LatestResult("incorrect", 5)}

    assert choose_weighted(candidates, latest, rng=lambda: 0.0) == "easy"
    assert choose_weighted(candidates, latest, rng=lambda: 0.99 / 16.5) == "easy"
    assert choose_weighted(candidates, latest, rng=lambda: 1.01 / 16.5) == "unseen"
    assert choose_weighted(candidates, latest, rng=lambda: 6.49 / 16.5) == "unseen"
    assert choose_weighted(candidates, latest, rng=lambda: 6.51 / 16.5) == "hard"
    assert choose_weighted(candidates, latest, rng=lambda: 0.999999) == "hard"


def test_weighted_draw_requires_candidates():
    with pytest.raises(ValueError):
        choose_weighted([], {})


# --- API-08: answer evaluation -----------------------------------------------


def _accepted(*texts: str) -> list[AcceptedAnswer[int]]:
    return [AcceptedAnswer(index, text) for index, text in enumerate(texts)]


@pytest.mark.parametrize(
    ("source", "target", "distance"),
    [("", "", 0), ("", "abc", 3), ("kitten", "sitting", 3), ("train", "trai", 1), ("abc", "abc", 0)],
)
def test_levenshtein(source, target, distance):
    assert levenshtein(source, target) == distance
    assert levenshtein(target, source) == distance


def test_case_folding_only():
    assert assess_answer("STRASSE", _accepted("Straße"), 20).outcome == "exact"
    assert assess_answer(" train", _accepted("train"), 20).outcome == "near"
    assert assess_answer("tráin", _accepted("train"), 0).outcome == "incorrect"


def test_threshold_is_inclusive_and_closest_answer_wins():
    near = assess_answer("homee", _accepted("house", "home"), Decimal("20.00"))
    assert (near.outcome, near.color, near.canonical.text, near.edit_distance) == ("near", "yellow", "home", 1)
    assert near.error_percentage == pytest.approx(20)

    incorrect = assess_answer("homee", _accepted("house", "home"), Decimal("19.99"))
    assert (incorrect.outcome, incorrect.color) == ("incorrect", "red")


def test_empty_submission_is_incorrect():
    result = assess_answer("", _accepted("train"), 20)
    assert (result.outcome, result.edit_distance, result.error_percentage) == ("incorrect", 5, 100)


def test_empty_accepted_answer_is_rejected():
    with pytest.raises(ValueError):
        assess_answer("x", _accepted(""), 20)


# --- API-11: period boundaries -----------------------------------------------

MOSCOW = ZoneInfo("Europe/Moscow")  # UTC+3 all year (no DST)


@pytest.mark.parametrize(
    ("period", "local_date", "starts_at", "ends_at"),
    [
        ("day", date(2026, 12, 1), datetime(2026, 11, 30, 21, tzinfo=UTC), datetime(2026, 12, 1, 21, tzinfo=UTC)),
        ("week", date(2026, 12, 6), datetime(2026, 11, 29, 21, tzinfo=UTC), datetime(2026, 12, 6, 21, tzinfo=UTC)),
        ("month", date(2026, 12, 31), datetime(2026, 11, 30, 21, tzinfo=UTC), datetime(2026, 12, 31, 21, tzinfo=UTC)),
        ("day", date(2026, 10, 25), datetime(2026, 10, 24, 21, tzinfo=UTC), datetime(2026, 10, 25, 21, tzinfo=UTC)),
    ],
)
def test_period_bounds(period, local_date, starts_at, ends_at):
    assert period_bounds(period, local_date, MOSCOW) == (starts_at, ends_at)
