"""Validate representative payloads against the OpenAPI component schemas.

Covers the static parts of API-01, API-04, API-07, API-08, API-10, API-11 and
API-12 and contract scenarios CT-02, CT-03, CT-09, CT-18 and CT-22 from
docs/modules/decks/api-test-plan.md. Runtime behaviour is out of scope here.
"""

import copy

import pytest

pytestmark = pytest.mark.contract

SESSION_ID = "6f0d7c1e-5f5a-4f37-9a43-0b6b1c4f8a01"
CARD_ID = "0b9e9c1a-3d0c-4a8e-9a55-4f0f2b0d7c02"
BATCH_ID = "c4a7f2de-1e4b-4c55-8d0e-7a2f6d3b9e03"
TIMESTAMP = "2026-12-01T09:30:00Z"

QUOTA = {"limit": 20, "presented": 3, "remaining": 17}

CARD = {
    "id": CARD_ID,
    "session_id": SESSION_ID,
    "prompt": "собака",
    "learning_language": "ru",
    "interface_locale": "en-US",
    "part_of_speech": "noun",
    "tags": ["animals"],
    "state": "awaiting_answer",
    "presented_at": TIMESTAMP,
}

SESSION_SUMMARY = {
    "id": SESSION_ID,
    "status": "active",
    "learning_language": "ru",
    "interface_locale": "en-US",
    "cefr_level": "B1",
    "filters": {"tags": ["animals"], "parts_of_speech": ["noun"]},
    "created_at": TIMESTAMP,
    "presented_count": 3,
}

SESSION = {
    **SESSION_SUMMARY,
    "daily_batch_id": BATCH_ID,
    "updated_at": TIMESTAMP,
    "current_card": CARD,
}

RATING = {"card_id": CARD_ID, "value": 3, "recorded_at": TIMESTAMP}

ASSESSMENT = {
    "card_id": CARD_ID,
    "answer": "Dog",
    "outcome": "exact",
    "color": "green",
    "canonical_answer": "dog",
    "edit_distance": 0,
    "error_percentage": 0,
    "threshold_percentage": 20,
    "assessed_at": TIMESTAMP,
    "rating": None,
}

PROGRESS = {
    "period": "week",
    "timezone": "Europe/Belgrade",
    "starts_at": "2026-11-29T23:00:00Z",
    "ends_at": "2026-12-06T23:00:00Z",
    "attempts": 4,
    "successful_attempts": 3,
    "success_rate": 0.75,
    "outcomes": {"exact": 2, "near": 1, "incorrect": 1},
    "mean_difficulty": 2.5,
}

PROBLEM = {
    "type": "https://linguaflow.example/problems/validation-error",
    "title": "Validation failed",
    "status": 422,
    "detail": "Rating must be between 1 and 5.",
    "code": "VALIDATION_ERROR",
    "request_id": "req-123",
    "errors": [{"field": "value", "code": "out_of_range", "message": "must be 1-5"}],
}


def with_changes(base: dict, **changes: object) -> dict:
    payload = copy.deepcopy(base)
    payload.update(changes)
    return payload


def without(base: dict, field: str) -> dict:
    payload = copy.deepcopy(base)
    del payload[field]
    return payload


def assert_valid(validator, payload: object) -> None:
    errors = [error.message for error in validator.iter_errors(payload)]
    assert errors == [], errors


def assert_invalid(validator, payload: object) -> None:
    assert not validator.is_valid(payload), f"payload unexpectedly valid: {payload!r}"


# --- Session filters (CT-02, API-04) ---------------------------------------------


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"filters": {}},
        {"filters": {"tags": ["animals"]}},
        {"filters": {"parts_of_speech": ["noun"]}},
        {"filters": {"tags": ["animals", "home"], "parts_of_speech": ["noun", "verb"]}},
    ],
    ids=["no-body-fields", "empty-filters", "tags-only", "pos-only", "both-filters"],
)
def test_create_session_request_accepts_optional_filters(schema_validator, payload: dict) -> None:
    assert_valid(schema_validator("CreateSessionRequest"), payload)


@pytest.mark.parametrize(
    "payload",
    [
        {"filters": {"cefr": ["B1"]}},
        {"filters": {"tags": ["animals"], "topic": "home"}},
        {"filters": {"tags": ["animals", "animals"]}},
        {"filters": {"parts_of_speech": [""]}},
        {"filters": {"tags": "animals"}},
        {"filters": None},
        {"locale": "de-DE"},
    ],
    ids=[
        "unknown-filter",
        "extra-filter-property",
        "duplicate-tag",
        "empty-part-of-speech",
        "tags-not-array",
        "null-filters",
        "unknown-top-level-field",
    ],
)
def test_create_session_request_rejects_invalid_filters(schema_validator, payload: dict) -> None:
    assert_invalid(schema_validator("CreateSessionRequest"), payload)


def test_available_filters_require_both_lists(schema_validator) -> None:
    validator = schema_validator("AvailableFilters")

    assert_valid(validator, {"tags": ["animals"], "parts_of_speech": ["noun"]})
    assert_valid(validator, {"tags": [], "parts_of_speech": []})
    assert_invalid(validator, {"tags": ["animals"]})
    assert_invalid(validator, {"parts_of_speech": ["noun"]})
    assert_invalid(validator, {"tags": ["animals", "animals"], "parts_of_speech": []})


# --- Session status filter (CT-08/CT-09 static part, D-017) -------------------------


@pytest.mark.parametrize("status", ["active", "complete", "abandoned"])
def test_session_status_accepts_known_values(schema_validator, status: str) -> None:
    assert_valid(schema_validator("SessionStatus"), status)


@pytest.mark.parametrize("status", ["unknown", "ACTIVE", "", "completed"])
def test_session_status_rejects_unsupported_values(schema_validator, status: str) -> None:
    assert_invalid(schema_validator("SessionStatus"), status)


def test_session_status_enum_is_exact(openapi_document: dict) -> None:
    assert openapi_document["components"]["schemas"]["SessionStatus"]["enum"] == [
        "active",
        "complete",
        "abandoned",
    ]


# --- Sessions and cards ---------------------------------------------------------------


def test_session_payloads(schema_validator) -> None:
    validator = schema_validator("Session")

    assert_valid(validator, SESSION)
    assert_valid(validator, with_changes(SESSION, current_card=None))
    assert_valid(validator, with_changes(SESSION, filters={}))
    assert_invalid(validator, without(SESSION, "current_card"))
    assert_invalid(validator, without(SESSION, "daily_batch_id"))
    assert_invalid(validator, without(SESSION, "filters"))
    assert_invalid(validator, with_changes(SESSION, status="paused"))
    assert_invalid(validator, with_changes(SESSION, cefr_level=None))


def test_list_sessions_response_payload(schema_validator) -> None:
    validator = schema_validator(
        "#/paths/~1sessions/get/responses/200/content/application~1json/schema"
    )

    assert_valid(validator, {"items": []})
    assert_valid(validator, {"items": [SESSION_SUMMARY]})
    assert_invalid(validator, {})
    assert_invalid(validator, {"items": [without(SESSION_SUMMARY, "interface_locale")]})


@pytest.mark.parametrize("state", ["awaiting_answer", "assessed", "rated"])
def test_card_states(schema_validator, state: str) -> None:
    assert_valid(schema_validator("Card"), with_changes(CARD, state=state))


def test_card_rejects_unknown_state_and_missing_fields(schema_validator) -> None:
    validator = schema_validator("Card")

    assert_invalid(validator, with_changes(CARD, state="skipped"))
    for field in ("id", "session_id", "prompt", "interface_locale", "part_of_speech", "tags"):
        assert_invalid(validator, without(CARD, field))


def test_card_does_not_expose_accepted_answers(openapi_document: dict) -> None:
    properties = openapi_document["components"]["schemas"]["Card"]["properties"]

    assert not {"answer", "answers", "accepted_answers", "canonical_answer"} & set(properties)


# --- Next-card variants (API-07, CT-10..CT-13, D-020) -----------------------------


def test_next_card_result_with_card(schema_validator) -> None:
    validator = schema_validator("NextCardResult")

    assert_valid(validator, {"kind": "card", "card": CARD, "quota": QUOTA})
    assert_invalid(validator, {"kind": "card", "quota": QUOTA})
    assert_invalid(validator, {"kind": "card", "card": CARD})


@pytest.mark.parametrize("kind", ["session_complete", "daily_limit_reached", "no_matching_words"])
def test_next_card_terminal_outcomes(schema_validator, kind: str) -> None:
    validator = schema_validator("NextCardResult")

    assert_valid(validator, {"kind": kind, "quota": QUOTA})
    assert_invalid(validator, {"kind": kind})


@pytest.mark.parametrize("kind", ["broadened_filters", "error", "", None])
def test_next_card_rejects_unknown_kinds(schema_validator, kind: object) -> None:
    assert_invalid(schema_validator("NextCardResult"), {"kind": kind, "quota": QUOTA})


def test_next_card_variant_set_is_exact(openapi_document: dict) -> None:
    variants = openapi_document["components"]["schemas"]["NextCardResult"]["oneOf"]
    kinds: set[str] = set()
    for variant in variants:
        kind = variant["properties"]["kind"]
        kinds |= {kind["const"]} if "const" in kind else set(kind["enum"])

    assert kinds == {"card", "session_complete", "daily_limit_reached", "no_matching_words"}


def test_quota_usage_counts_are_non_negative(schema_validator) -> None:
    validator = schema_validator("QuotaUsage")

    assert_valid(validator, {"limit": 20, "presented": 20, "remaining": 0})
    assert_invalid(validator, {"limit": 20, "presented": 21, "remaining": -1})
    assert_invalid(validator, {"limit": 20, "presented": 0})


# --- Daily batch (API-03, CT-03 static part) -----------------------------------------


def test_daily_batch_status_without_batch(schema_validator) -> None:
    validator = schema_validator("DailyBatchStatus")
    empty = {
        "batch_id": None,
        "batch_date": "2026-12-01",
        "timezone": "Europe/Belgrade",
        "learning_language": "ru",
        "cefr_level": None,
        "quota_limit": 20,
        "presented_count": 0,
        "remaining_count": 20,
    }

    assert_valid(validator, empty)
    assert_valid(validator, with_changes(empty, batch_id=BATCH_ID, cefr_level="B1"))
    # Absent batch is represented by explicit nulls, not missing fields.
    assert_invalid(validator, without(empty, "batch_id"))
    assert_invalid(validator, without(empty, "cefr_level"))
    assert_invalid(validator, with_changes(empty, cefr_level="Z9"))
    assert_invalid(validator, with_changes(empty, remaining_count=-1))


# --- Answers (API-08, API-09, CT-18, D-022) --------------------------------------------


@pytest.mark.parametrize(
    "answer",
    ["", " ", "dog", " Dog, ", "café", "x" * 5000],
    ids=["empty", "whitespace", "plain", "punctuation-and-spaces", "combining-mark", "max-length"],
)
def test_submit_answer_accepts_any_string_up_to_limit(schema_validator, answer: str) -> None:
    assert_valid(schema_validator("SubmitAnswerRequest"), {"answer": answer})


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"answer": None},
        {"answer": 42},
        {"answer": "x" * 5001},
        {"answer": "dog", "outcome": "exact"},
        {"answer": "dog", "card_id": CARD_ID},
    ],
    ids=["missing", "null", "number", "too-long", "client-outcome", "card-id-in-body"],
)
def test_submit_answer_rejects_invalid_payloads(schema_validator, payload: dict) -> None:
    assert_invalid(schema_validator("SubmitAnswerRequest"), payload)


def test_submit_answer_schema_does_not_normalise_text(openapi_document: dict) -> None:
    answer = openapi_document["components"]["schemas"]["SubmitAnswerRequest"]["properties"][
        "answer"
    ]

    assert not {"pattern", "minLength", "format", "enum"} & set(answer)


@pytest.mark.parametrize(
    ("outcome", "color"),
    [("exact", "green"), ("near", "yellow"), ("incorrect", "red")],
)
def test_answer_assessment_outcomes(schema_validator, outcome: str, color: str) -> None:
    assert_valid(
        schema_validator("AnswerAssessment"),
        with_changes(ASSESSMENT, outcome=outcome, color=color),
    )


def test_answer_assessment_constraints(schema_validator) -> None:
    validator = schema_validator("AnswerAssessment")

    assert_valid(validator, with_changes(ASSESSMENT, answer=""))
    assert_valid(validator, with_changes(ASSESSMENT, rating=RATING))
    assert_valid(validator, without(ASSESSMENT, "rating"))
    assert_invalid(validator, with_changes(ASSESSMENT, outcome="partial"))
    assert_invalid(validator, with_changes(ASSESSMENT, color="orange"))
    assert_invalid(validator, with_changes(ASSESSMENT, error_percentage=100.5))
    assert_invalid(validator, with_changes(ASSESSMENT, threshold_percentage=-1))
    assert_invalid(validator, with_changes(ASSESSMENT, edit_distance=-1))
    for field in (
        "card_id",
        "answer",
        "outcome",
        "color",
        "canonical_answer",
        "edit_distance",
        "error_percentage",
        "threshold_percentage",
        "assessed_at",
    ):
        assert_invalid(validator, without(ASSESSMENT, field))


def test_assessment_enums_are_exact(openapi_document: dict) -> None:
    schemas = openapi_document["components"]["schemas"]

    assert schemas["AssessmentOutcome"]["enum"] == ["exact", "near", "incorrect"]
    assert schemas["AssessmentColor"]["enum"] == ["green", "yellow", "red"]


# --- Ratings (API-10, CT-22) -----------------------------------------------------------


@pytest.mark.parametrize("value", [1, 2, 3, 4, 5])
def test_rating_request_accepts_one_to_five(schema_validator, value: int) -> None:
    assert_valid(schema_validator("SetRatingRequest"), {"value": value})


@pytest.mark.parametrize(
    "payload",
    [{"value": 0}, {"value": 6}, {"value": -1}, {"value": 2.5}, {"value": "3"}, {"value": None}, {}, {"value": 3, "card_id": CARD_ID}],
    ids=["zero", "six", "negative", "fraction", "string", "null", "missing", "extra-field"],
)
def test_rating_request_rejects_invalid_values(schema_validator, payload: dict) -> None:
    assert_invalid(schema_validator("SetRatingRequest"), payload)


def test_rating_response(schema_validator) -> None:
    validator = schema_validator("Rating")

    assert_valid(validator, RATING)
    assert_invalid(validator, with_changes(RATING, value=6))
    assert_invalid(validator, without(RATING, "recorded_at"))


# --- Progress (API-11, CT-24/CT-25 static part) --------------------------------------


@pytest.mark.parametrize("period", ["day", "week", "month"])
def test_progress_periods(schema_validator, period: str) -> None:
    assert_valid(schema_validator("ProgressSummary"), with_changes(PROGRESS, period=period))


def test_progress_without_attempts_or_ratings_uses_null_rates(schema_validator) -> None:
    validator = schema_validator("ProgressSummary")
    empty = with_changes(
        PROGRESS,
        attempts=0,
        successful_attempts=0,
        success_rate=None,
        outcomes={"exact": 0, "near": 0, "incorrect": 0},
        mean_difficulty=None,
    )

    assert_valid(validator, empty)
    assert_valid(validator, with_changes(PROGRESS, mean_difficulty=None))
    # Rates must be present as explicit nulls rather than omitted.
    assert_invalid(validator, without(empty, "success_rate"))
    assert_invalid(validator, without(empty, "mean_difficulty"))


def test_progress_constraints(schema_validator) -> None:
    validator = schema_validator("ProgressSummary")

    assert_invalid(validator, with_changes(PROGRESS, period="year"))
    assert_invalid(validator, with_changes(PROGRESS, success_rate=1.2))
    assert_invalid(validator, with_changes(PROGRESS, success_rate=-0.1))
    assert_invalid(validator, with_changes(PROGRESS, mean_difficulty=0.5))
    assert_invalid(validator, with_changes(PROGRESS, mean_difficulty=5.5))
    assert_invalid(validator, with_changes(PROGRESS, outcomes={"exact": 1, "near": 1}))
    for field in ("starts_at", "ends_at", "timezone", "successful_attempts"):
        assert_invalid(validator, without(PROGRESS, field))


# --- Problem details (API-12) ----------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (400, "INVALID_FILTER"),
        (400, "INVALID_CONTEXT"),
        (404, "SESSION_NOT_FOUND"),
        (409, "IDEMPOTENCY_KEY_REUSED"),
        (409, "CARD_ALREADY_ASSESSED"),
        (409, "RATING_ALREADY_RECORDED"),
        (422, "VALIDATION_ERROR"),
        (503, "DEPENDENCY_UNAVAILABLE"),
    ],
)
def test_problem_accepts_documented_codes(schema_validator, status: int, code: str) -> None:
    assert_valid(
        schema_validator("Problem"),
        with_changes(without(PROBLEM, "errors"), status=status, code=code),
    )


def test_problem_required_fields(schema_validator) -> None:
    validator = schema_validator("Problem")

    assert_valid(validator, PROBLEM)
    for field in ("type", "title", "status", "detail", "code", "request_id"):
        assert_invalid(validator, without(PROBLEM, field))
    assert_invalid(validator, with_changes(PROBLEM, status="422"))
    assert_invalid(validator, with_changes(PROBLEM, errors=[{"field": "value"}]))
