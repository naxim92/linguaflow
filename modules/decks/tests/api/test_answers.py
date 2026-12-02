"""Answer assessment and answer idempotency over HTTP.

api-test-plan.md: API-08, API-09, API-12; CT-15 to CT-20a, CT-27 (answer write).
Seeded threshold is 20%; error percentage is 100 * distance / max(lengths).
"""

from __future__ import annotations

import uuid

import pytest

ONLY_POEZD = {"tags": ["travel"], "parts_of_speech": ["noun"]}  # accepted: "train"
ONLY_DOM = {"tags": ["home"], "parts_of_speech": ["noun"]}  # accepted: "house", "home"
PROBE_TAG = {"tags": ["probe"]}


@pytest.fixture
def add_probe_word(db_connection):
    """Insert one extra eligible B1 ``ru`` word tagged ``probe`` with given answers."""

    def add(lemma: str, *answers: str) -> None:
        tag_id, item_id = uuid.uuid4(), uuid.uuid4()
        db_connection.execute(
            "INSERT INTO decks.vocabulary_tag (id, learning_language, tag_key, display_name) "
            "VALUES (%s, 'ru', 'probe', 'Probe')",
            (tag_id,),
        )
        db_connection.execute(
            "INSERT INTO decks.vocabulary_item (id, learning_language, cefr_level, lemma, part_of_speech) "
            "VALUES (%s, 'ru', 'B1', %s, 'noun')",
            (item_id, lemma),
        )
        db_connection.execute(
            "INSERT INTO decks.vocabulary_item_tag (vocabulary_item_id, tag_id) VALUES (%s, %s)",
            (item_id, tag_id),
        )
        for answer in answers:
            db_connection.execute(
                "INSERT INTO decks.accepted_answer (vocabulary_item_id, interface_locale, answer_text) "
                "VALUES (%s, 'en-US', %s)",
                (item_id, answer),
            )

    return add


def _card(decks, filters: dict) -> dict:
    return decks.reserve_card(decks.create_session(filters)["id"])


def _assert_assessment(assessment: dict, *, outcome: str, canonical: str, distance: int, percentage: float):
    color = {"exact": "green", "near": "yellow", "incorrect": "red"}[outcome]
    assert (assessment["outcome"], assessment["color"]) == (outcome, color)
    assert assessment["canonical_answer"] == canonical
    assert assessment["edit_distance"] == distance
    assert assessment["error_percentage"] == pytest.approx(percentage, abs=1e-3)


def test_case_only_difference_is_exact(decks):
    """CT-15."""
    card = _card(decks, ONLY_POEZD)

    assessment = decks.answer(card["id"], "TrAiN")

    _assert_assessment(assessment, outcome="exact", canonical="train", distance=0, percentage=0)
    assert assessment["card_id"] == card["id"]
    assert assessment["answer"] == "TrAiN"
    assert assessment["threshold_percentage"] == pytest.approx(20)


def test_comparison_uses_unicode_case_folding(decks, add_probe_word):
    """API-08: full case folding (ß folds to ss), not just lower-casing."""
    add_probe_word("улица", "Straße")
    card = _card(decks, PROBE_TAG)

    assessment = decks.answer(card["id"], "STRASSE")

    _assert_assessment(assessment, outcome="exact", canonical="Straße", distance=0, percentage=0)


def test_exact_match_to_any_accepted_answer_returns_that_answer(decks):
    card = _card(decks, ONLY_DOM)

    assessment = decks.answer(card["id"], "HOME")

    _assert_assessment(assessment, outcome="exact", canonical="home", distance=0, percentage=0)


def test_closest_accepted_answer_is_canonical(decks):
    """"homee" is 1/5 from "home" (20%) and 2/5 from "house" (40%)."""
    card = _card(decks, ONLY_DOM)

    assessment = decks.answer(card["id"], "homee")

    _assert_assessment(assessment, outcome="near", canonical="home", distance=1, percentage=20)


@pytest.mark.parametrize(
    ("answer", "outcome", "distance", "percentage"),
    [
        ("trainn", "near", 1, 100 / 6),  # below threshold
        ("trai", "near", 1, 20.0),  # exactly at threshold (inclusive)
        ("tra", "incorrect", 2, 40.0),  # above threshold
    ],
    ids=["below", "at", "above"],
)
def test_near_threshold_is_inclusive(decks, answer, outcome, distance, percentage):
    """CT-16."""
    card = _card(decks, ONLY_POEZD)

    assessment = decks.answer(card["id"], answer)

    _assert_assessment(assessment, outcome=outcome, canonical="train", distance=distance, percentage=percentage)
    assert assessment["threshold_percentage"] == pytest.approx(20)


def test_threshold_is_read_from_database_configuration(decks, db_connection):
    """CT-16 / spec: 20% is just above a configured 19.99% threshold."""
    db_connection.execute("UPDATE decks.decks_settings SET near_threshold_percent = 19.99 WHERE id = 1")
    card = _card(decks, ONLY_POEZD)

    assessment = decks.answer(card["id"], "trai")

    _assert_assessment(assessment, outcome="incorrect", canonical="train", distance=1, percentage=20)
    assert assessment["threshold_percentage"] == pytest.approx(19.99)


@pytest.mark.parametrize(
    ("answer", "length"),
    [("train ", 6), (" train", 6), ("train.", 6), ("tráin", 5)],
    ids=["trailing-space", "leading-space", "punctuation", "diacritic"],
)
def test_whitespace_punctuation_and_diacritics_are_significant(decks, answer, length):
    """CT-17: no trimming or normalization before comparison."""
    card = _card(decks, ONLY_POEZD)

    assessment = decks.answer(card["id"], answer)

    _assert_assessment(assessment, outcome="near", canonical="train", distance=1, percentage=100 / length)
    assert assessment["answer"] == answer


def test_answer_with_comma_matches_ignoring_case(decks, add_probe_word):
    """Spec acceptance example: punctuation inside a multi-translation answer."""
    add_probe_word("держать", "hold, occupy")
    exact_card = _card(decks, PROBE_TAG)

    assert decks.answer(exact_card["id"], "HOLD, OCCUPY")["outcome"] == "exact"


def test_missing_comma_is_not_exact(decks, add_probe_word):
    add_probe_word("держать", "hold, occupy")
    card = _card(decks, PROBE_TAG)

    assessment = decks.answer(card["id"], "hold occupy")

    assert assessment["outcome"] != "exact"
    assert assessment["edit_distance"] == 1


def test_empty_answer_is_incorrect(decks, row_count):
    """CT-18 / D-022."""
    card = _card(decks, ONLY_POEZD)

    assessment = decks.answer(card["id"], "")

    _assert_assessment(assessment, outcome="incorrect", canonical="train", distance=5, percentage=100)
    assert assessment["answer"] == ""
    assert assessment["rating"] is None
    assert row_count("answer_assessment") == 1


def test_identical_replay_returns_stored_assessment_after_card_advanced(decks, test_clock, row_count):
    """CT-19 / API-09."""
    session = decks.create_session()
    card = decks.reserve_card(session["id"])
    key = str(uuid.uuid4())
    original = decks.answer(card["id"], "wrong", key=key)
    decks.rate(card["id"], 4)
    decks.reserve_card(session["id"])
    test_clock.set("2026-12-01T09:30:00+00:00")

    replay = decks.answer(card["id"], "wrong", key=key)

    assert {k: v for k, v in replay.items() if k != "rating"} == {
        k: v for k, v in original.items() if k != "rating"
    }
    assert row_count("answer_assessment") == 1


def test_key_reused_with_different_answer_conflicts(decks, row_count):
    """CT-20: the original assessment is unchanged."""
    card = _card(decks, ONLY_POEZD)
    key = str(uuid.uuid4())
    original = decks.answer(card["id"], "train", key=key)

    decks.problem(
        "submitAnswer",
        409,
        "IDEMPOTENCY_KEY_REUSED",
        path_params={"cardId": card["id"]},
        json={"answer": "trai"},
        headers={"Idempotency-Key": key},
    )

    assert decks.answer(card["id"], "train", key=key) == original
    assert row_count("answer_assessment") == 1


def test_key_reused_for_different_card_conflicts(decks, row_count):
    """CT-20: a key is bound to the card it was first used with."""
    session = decks.create_session()
    first = decks.reserve_card(session["id"])
    key = str(uuid.uuid4())
    decks.answer(first["id"], "wrong", key=key)
    decks.rate(first["id"], 3)
    second = decks.reserve_card(session["id"])

    decks.problem(
        "submitAnswer",
        409,
        "IDEMPOTENCY_KEY_REUSED",
        path_params={"cardId": second["id"]},
        json={"answer": "wrong"},
        headers={"Idempotency-Key": key},
    )

    assert row_count("answer_assessment") == 1
    assert decks.get_session(session["id"])["current_card"]["id"] == second["id"]


def test_new_key_for_assessed_card_conflicts(decks, row_count):
    """CT-20a."""
    card = _card(decks, ONLY_POEZD)
    decks.answer(card["id"], "train")

    decks.problem(
        "submitAnswer",
        409,
        "CARD_ALREADY_ASSESSED",
        path_params={"cardId": card["id"]},
        json={"answer": "train"},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )

    assert row_count("answer_assessment") == 1


@pytest.mark.parametrize(
    "body",
    [{}, {"answer": None}, {"answer": 5}, {"answer": "train", "extra": 1}, {"answer": "x" * 5001}],
    ids=["missing", "null", "not-string", "unknown-property", "too-long"],
)
def test_invalid_answer_body_is_rejected(decks, row_count, body):
    """API-12: body violations are 422 and nothing is persisted."""
    card = _card(decks, ONLY_POEZD)

    decks.problem(
        "submitAnswer",
        422,
        "VALIDATION_ERROR",
        path_params={"cardId": card["id"]},
        json=body,
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )

    assert row_count("answer_assessment") == 0


def test_answer_for_unknown_card_is_not_found(decks):
    decks.problem(
        "submitAnswer",
        404,
        "CARD_NOT_FOUND",
        path_params={"cardId": str(uuid.uuid4())},
        json={"answer": "train"},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )


def test_unavailable_persistence_does_not_acknowledge_answer(decks, unreachable_database, row_count):
    """CT-27: 503, no partial state, and the same request can be retried."""
    session = decks.create_session(ONLY_POEZD)
    card = decks.reserve_card(session["id"])
    key = str(uuid.uuid4())

    with unreachable_database():
        decks.problem(
            "submitAnswer",
            503,
            "DEPENDENCY_UNAVAILABLE",
            path_params={"cardId": card["id"]},
            json={"answer": "train"},
            headers={"Idempotency-Key": key},
        )

    assert row_count("answer_assessment") == 0
    assert decks.get_session(session["id"])["current_card"]["state"] == "awaiting_answer"
    assert decks.answer(card["id"], "train", key=key)["outcome"] == "exact"
