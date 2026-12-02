"""Answer evaluation policy (spec: Answer comparison; D-009, D-010, D-022).

Comparison applies Unicode case folding only: no trimming, whitespace,
punctuation or diacritic normalization. Exact match after folding is
``exact``; otherwise the error percentage ``100 * distance / max(lengths)``
against the closest accepted answer is ``near`` when at or below the
threshold (inclusive) and ``incorrect`` above it.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Generic, TypeVar

T = TypeVar("T")

COLORS = {"exact": "green", "near": "yellow", "incorrect": "red"}


@dataclass(frozen=True)
class AcceptedAnswer(Generic[T]):
    ref: T
    text: str


@dataclass(frozen=True)
class Assessment(Generic[T]):
    outcome: str
    canonical: AcceptedAnswer[T]
    edit_distance: int
    error_percentage: float

    @property
    def color(self) -> str:
        return COLORS[self.outcome]


def levenshtein(source: str, target: str) -> int:
    """Character (code point) Levenshtein distance."""
    if len(source) < len(target):
        source, target = target, source
    previous = list(range(len(target) + 1))
    for i, source_char in enumerate(source, start=1):
        current = [i]
        for j, target_char in enumerate(target, start=1):
            current.append(
                min(
                    previous[j] + 1,
                    current[j - 1] + 1,
                    previous[j - 1] + (source_char != target_char),
                )
            )
        previous = current
    return previous[-1]


def assess_answer(
    submitted: str, accepted: Sequence[AcceptedAnswer[T]], threshold_percentage: Decimal | float
) -> Assessment[T]:
    """Assess ``submitted`` against non-empty accepted answers.

    Ties between equally close accepted answers keep the first in ``accepted``.
    """
    if not accepted:
        raise ValueError("at least one accepted answer is required")
    if any(answer.text == "" for answer in accepted):
        raise ValueError("accepted answers must be non-empty")

    folded = submitted.casefold()
    best: tuple[float, int, AcceptedAnswer[T]] | None = None
    for answer in accepted:
        expected = answer.text.casefold()
        if folded == expected:
            return Assessment("exact", answer, 0, 0.0)
        distance = levenshtein(folded, expected)
        percentage = 100 * distance / max(len(folded), len(expected))
        if best is None or percentage < best[0]:
            best = (percentage, distance, answer)

    assert best is not None
    percentage, distance, answer = best
    outcome = "near" if percentage <= float(threshold_percentage) else "incorrect"
    return Assessment(outcome, answer, distance, percentage)
