"""Review-priority and weighted selection policy (spec; D-018).

``priority_score = 0.7 * error_score + 0.3 * difficulty_score`` from the
latest assessment of the word for the same user, learning language and CEFR
level (interface locale does not partition progress). Outcomes map to error
scores ``exact=0``, ``near=0.5``, ``incorrect=1``; a rating maps to
``(rating - 1) / 4`` and an unrated assessment uses ``0.5``. A word without
assessment has neutral priority ``0.5``. Words are drawn at random with
weight ``1 + 9 * priority_score``.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TypeVar

T = TypeVar("T")

ERROR_WEIGHT = 0.7
DIFFICULTY_WEIGHT = 0.3
NEUTRAL_SCORE = 0.5
ERROR_SCORES = {"exact": 0.0, "near": 0.5, "incorrect": 1.0}


@dataclass(frozen=True)
class LatestResult:
    outcome: str
    rating: int | None


def priority_score(latest: LatestResult | None) -> float:
    if latest is None:
        return NEUTRAL_SCORE
    error_score = ERROR_SCORES[latest.outcome]
    difficulty_score = NEUTRAL_SCORE if latest.rating is None else (latest.rating - 1) / 4
    return ERROR_WEIGHT * error_score + DIFFICULTY_WEIGHT * difficulty_score


def selection_weight(latest: LatestResult | None) -> float:
    return 1 + 9 * priority_score(latest)


def choose_weighted(
    candidates: Sequence[T],
    latest_results: dict[T, LatestResult],
    rng: Callable[[], float] = random.random,
) -> T:
    """Draw one candidate with probability proportional to its selection weight."""
    if not candidates:
        raise ValueError("no candidates to choose from")
    weights = [selection_weight(latest_results.get(candidate)) for candidate in candidates]
    point = rng() * sum(weights)
    cumulative = 0.0
    for candidate, weight in zip(candidates, weights, strict=True):
        cumulative += weight
        if point < cumulative:
            return candidate
    return candidates[-1]
