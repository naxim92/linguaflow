"""Progress history over HTTP.

api-test-plan.md: API-11; CT-24, CT-25.
Europe/Moscow is UTC+3 all year (no DST), so local midnight is 21:00 UTC of the previous day.
"""

from __future__ import annotations

from datetime import datetime

import pytest

ONLY_POEZD = {"tags": ["travel"], "parts_of_speech": ["noun"]}  # accepted: "train"
ONLY_EHAT = {"tags": ["travel"], "parts_of_speech": ["verb"]}  # accepted: "to go", "to ride"
ONLY_DOM = {"tags": ["home"], "parts_of_speech": ["noun"]}  # accepted: "house", "home"
PREVIOUS_DAY = {"X-Local-Date": "2026-11-30"}

EMPTY_OUTCOMES = {"exact": 0, "near": 0, "incorrect": 0}


def _instant(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


@pytest.mark.parametrize(
    ("period", "local_date", "starts_at", "ends_at"),
    [
        ("day", "2026-12-01", "2026-11-30T21:00:00+00:00", "2026-12-01T21:00:00+00:00"),
        ("week", "2026-12-01", "2026-11-29T21:00:00+00:00", "2026-12-06T21:00:00+00:00"),
        ("month", "2026-12-01", "2026-11-30T21:00:00+00:00", "2026-12-31T21:00:00+00:00"),
        # Periods around 2026-10-25 (a DST change in other zones) keep the fixed +03:00 offset.
        ("day", "2026-10-25", "2026-10-24T21:00:00+00:00", "2026-10-25T21:00:00+00:00"),
        ("week", "2026-10-25", "2026-10-18T21:00:00+00:00", "2026-10-25T21:00:00+00:00"),
        ("month", "2026-10-15", "2026-09-30T21:00:00+00:00", "2026-10-31T21:00:00+00:00"),
    ],
)
def test_empty_period_has_explicit_utc_boundaries_and_null_rates(
    decks, row_count, period, local_date, starts_at, ends_at
):
    """CT-24 boundaries and CT-25 (no assessments): rates are null, not zero."""
    progress = decks.progress(period, headers={"X-Local-Date": local_date})

    assert progress["period"] == period
    assert progress["timezone"] == "Europe/Moscow"
    assert _instant(progress["starts_at"]) == _instant(starts_at)
    assert _instant(progress["ends_at"]) == _instant(ends_at)
    assert progress["attempts"] == 0
    assert progress["successful_attempts"] == 0
    assert progress["outcomes"] == EMPTY_OUTCOMES
    assert progress["success_rate"] is None
    assert progress["mean_difficulty"] is None
    assert row_count("daily_batch") == 0


def test_assessments_without_ratings_have_null_mean_difficulty(decks):
    """CT-25."""
    decks.practice(decks.create_session(ONLY_POEZD)["id"], "train", rating=None)

    progress = decks.progress("day")

    assert progress["attempts"] == 1
    assert progress["successful_attempts"] == 1
    assert progress["outcomes"] == {"exact": 1, "near": 0, "incorrect": 0}
    assert progress["success_rate"] == pytest.approx(1)
    assert progress["mean_difficulty"] is None


@pytest.fixture
def attempts_around_midnight(decks, test_clock):
    """Three attempts near the 2026-12-01 Moscow day boundary (= 21:00 UTC on 11-30).

    1. 2026-11-30 23:30 local: "train", exact, rated 2  (Nov 30 / this week)
    2. 2026-12-01 00:30 local: "wrong", incorrect, rated 4
    3. 2026-12-01 12:00 local: "homee", near, unrated
    """
    test_clock.set("2026-11-30T20:30:00+00:00")
    decks.practice(decks.create_session(ONLY_POEZD, headers=PREVIOUS_DAY)["id"], "train", 2, headers=PREVIOUS_DAY)
    test_clock.set("2026-11-30T21:30:00+00:00")
    decks.practice(decks.create_session(ONLY_EHAT)["id"], "wrong", 4)
    test_clock.set("2026-12-01T09:00:00+00:00")
    decks.practice(decks.create_session(ONLY_DOM)["id"], "homee", None)


@pytest.mark.parametrize(
    ("period", "attempts", "outcomes", "mean_difficulty"),
    [
        ("day", 2, {"exact": 0, "near": 1, "incorrect": 1}, 4.0),
        ("week", 3, {"exact": 1, "near": 1, "incorrect": 1}, 3.0),
        ("month", 2, {"exact": 0, "near": 1, "incorrect": 1}, 4.0),
    ],
)
def test_only_attempts_inside_period_count(
    decks, attempts_around_midnight, period, attempts, outcomes, mean_difficulty
):
    """CT-24 / API-11: windows follow device-local calendar boundaries;
    exact and near are successful; mean difficulty uses rated attempts only."""
    progress = decks.progress(period)

    successful = outcomes["exact"] + outcomes["near"]
    assert progress["attempts"] == attempts
    assert progress["outcomes"] == outcomes
    assert progress["successful_attempts"] == successful
    assert progress["success_rate"] == pytest.approx(successful / attempts)
    assert progress["mean_difficulty"] == pytest.approx(mean_difficulty)


def test_progress_is_not_split_by_interface_locale(decks, attempts_around_midnight):
    """Spec (progress and prioritization): interface locale does not partition progress."""
    progress = decks.progress("week", headers={"X-Interface-Locale": "sr-Latn"})

    assert progress["attempts"] == 3
