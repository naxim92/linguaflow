"""Static checks of the declared Decks operations (routes, parameters, responses).

The expectations below mirror the endpoint map in docs/modules/decks/api.md and
decisions D-019..D-021. Any unexpected route, method, parameter, status, or
media-type change must fail here.
"""

import pytest

pytestmark = pytest.mark.contract

HTTP_METHODS = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}

COMMON_ERRORS = {"400", "401", "403", "503"}

EXPECTED_OPERATIONS: dict[tuple[str, str], tuple[str, set[str]]] = {
    ("/daily-batch", "get"): ("getCurrentDailyBatch", {"200"} | COMMON_ERRORS),
    ("/sessions", "get"): ("listSessions", {"200"} | COMMON_ERRORS),
    ("/sessions", "post"): ("createSession", {"201", "422"} | COMMON_ERRORS),
    ("/filters", "get"): ("getAvailableFilters", {"200"} | COMMON_ERRORS),
    ("/sessions/{sessionId}", "get"): ("getSession", {"200", "404"} | COMMON_ERRORS),
    ("/sessions/{sessionId}/next-card", "post"): (
        "reserveNextCard",
        {"200", "404", "409"} | COMMON_ERRORS,
    ),
    ("/cards/{cardId}/answer", "post"): (
        "submitAnswer",
        {"200", "404", "409", "422"} | COMMON_ERRORS,
    ),
    ("/cards/{cardId}/rating", "put"): (
        "setCardDifficultyRating",
        {"200", "404", "409", "422"} | COMMON_ERRORS,
    ),
    ("/progress", "get"): ("getProgress", {"200", "422"} | COMMON_ERRORS),
}

CONTEXT_HEADERS = {
    ("X-User-Id", "header"),
    ("X-Learning-Language", "header"),
    ("X-Interface-Locale", "header"),
    ("X-CEFR-Level", "header"),
    ("X-Device-Timezone", "header"),
    ("X-Local-Date", "header"),
}

EXTRA_PARAMETERS: dict[str, set[tuple[str, str]]] = {
    "getCurrentDailyBatch": set(),
    "listSessions": {("status", "query")},
    "createSession": set(),
    "getAvailableFilters": set(),
    "getSession": {("sessionId", "path")},
    "reserveNextCard": {("sessionId", "path")},
    "submitAnswer": {("cardId", "path"), ("Idempotency-Key", "header")},
    "setCardDifficultyRating": {("cardId", "path")},
    "getProgress": {("period", "query")},
}

SUCCESS_SCHEMAS = {
    "getCurrentDailyBatch": ("200", "#/components/schemas/DailyBatchStatus"),
    "createSession": ("201", "#/components/schemas/Session"),
    "getAvailableFilters": ("200", "#/components/schemas/AvailableFilters"),
    "getSession": ("200", "#/components/schemas/Session"),
    "reserveNextCard": ("200", "#/components/schemas/NextCardResult"),
    "submitAnswer": ("200", "#/components/schemas/AnswerAssessment"),
    "setCardDifficultyRating": ("200", "#/components/schemas/Rating"),
    "getProgress": ("200", "#/components/schemas/ProgressSummary"),
}

REQUEST_BODIES = {
    "createSession": "#/components/schemas/CreateSessionRequest",
    "submitAnswer": "#/components/schemas/SubmitAnswerRequest",
    "setCardDifficultyRating": "#/components/schemas/SetRatingRequest",
}

ERROR_RESPONSE_REFS = {
    "400": "#/components/responses/BadRequest",
    "401": "#/components/responses/Unauthorized",
    "403": "#/components/responses/Forbidden",
    "404": "#/components/responses/NotFound",
    "409": "#/components/responses/Conflict",
    "422": "#/components/responses/ValidationError",
    "503": "#/components/responses/Unavailable",
}


def resolve(document: dict, node: dict) -> dict:
    while "$ref" in node:
        ref = node["$ref"]
        assert ref.startswith("#/"), f"external reference not expected: {ref}"
        node = document
        for part in ref[2:].split("/"):
            node = node[part.replace("~1", "/").replace("~0", "~")]
    return node


def operations(document: dict) -> dict[tuple[str, str], dict]:
    return {
        (path, method): operation
        for path, item in document["paths"].items()
        for method, operation in item.items()
        if method in HTTP_METHODS
    }


def operation_by_id(document: dict, operation_id: str) -> dict:
    for operation in operations(document).values():
        if operation["operationId"] == operation_id:
            return operation
    raise AssertionError(f"operation {operation_id} not declared")


def parameters(document: dict, operation: dict) -> dict[tuple[str, str], dict]:
    resolved = [resolve(document, p) for p in operation.get("parameters", [])]
    keyed = {(p["name"], p["in"]): p for p in resolved}
    assert len(keyed) == len(resolved), "duplicate parameter declaration"
    return keyed


def test_declared_routes_and_methods_match_endpoint_map(openapi_document: dict) -> None:
    assert set(operations(openapi_document)) == set(EXPECTED_OPERATIONS)
    assert not any(
        key for item in openapi_document["paths"].values() for key in item
        if key not in HTTP_METHODS
    ), "path-level parameters or extensions are not part of the agreed contract"


@pytest.mark.parametrize(
    ("route", "operation_id"),
    [(route, spec[0]) for route, spec in EXPECTED_OPERATIONS.items()],
    ids=[f"{m.upper()} {p}" for p, m in EXPECTED_OPERATIONS],
)
def test_operation_ids(openapi_document: dict, route: tuple[str, str], operation_id: str) -> None:
    path, method = route
    assert openapi_document["paths"][path][method]["operationId"] == operation_id


def test_operation_ids_are_unique(openapi_document: dict) -> None:
    ids = [op["operationId"] for op in operations(openapi_document).values()]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize(
    ("route", "statuses"),
    [(route, spec[1]) for route, spec in EXPECTED_OPERATIONS.items()],
    ids=[f"{m.upper()} {p}" for p, m in EXPECTED_OPERATIONS],
)
def test_response_statuses(openapi_document: dict, route: tuple[str, str], statuses: set[str]) -> None:
    path, method = route
    assert set(openapi_document["paths"][path][method]["responses"]) == statuses


@pytest.mark.parametrize("operation_id", sorted(EXTRA_PARAMETERS))
def test_operation_parameters(openapi_document: dict, operation_id: str) -> None:
    operation = operation_by_id(openapi_document, operation_id)
    declared = parameters(openapi_document, operation)

    assert set(declared) == CONTEXT_HEADERS | EXTRA_PARAMETERS[operation_id]
    for key in CONTEXT_HEADERS:
        assert declared[key]["required"] is True, key
    for name, location in EXTRA_PARAMETERS[operation_id]:
        if location == "path":
            assert declared[(name, location)]["required"] is True
            assert declared[(name, location)]["schema"] == {"type": "string", "format": "uuid"}


def test_context_header_schemas(openapi_document: dict) -> None:
    declared = parameters(openapi_document, operation_by_id(openapi_document, "getSession"))

    assert declared[("X-User-Id", "header")]["schema"] == {
        "type": "string",
        "minLength": 1,
        "maxLength": 200,
    }
    assert declared[("X-CEFR-Level", "header")]["schema"] == {
        "$ref": "#/components/schemas/CefrLevel"
    }
    assert openapi_document["components"]["schemas"]["CefrLevel"]["enum"] == [
        "A1", "A2", "B1", "B2", "C1", "C2",
    ]
    assert declared[("X-Local-Date", "header")]["schema"] == {
        "type": "string",
        "format": "date",
    }
    assert declared[("X-Device-Timezone", "header")]["schema"]["type"] == "string"
    for language_header in ("X-Learning-Language", "X-Interface-Locale"):
        assert declared[(language_header, "header")]["schema"] == {
            "type": "string",
            "minLength": 2,
            "maxLength": 35,
        }


def test_session_status_filter_is_optional_and_enumerated(openapi_document: dict) -> None:
    declared = parameters(openapi_document, operation_by_id(openapi_document, "listSessions"))
    status = declared[("status", "query")]

    assert status.get("required", False) is False
    assert status["schema"] == {"$ref": "#/components/schemas/SessionStatus"}
    assert "INVALID_FILTER" in status["description"]


def test_progress_period_is_required_and_enumerated(openapi_document: dict) -> None:
    declared = parameters(openapi_document, operation_by_id(openapi_document, "getProgress"))
    period = declared[("period", "query")]

    assert period["required"] is True
    assert period["schema"] == {"type": "string", "enum": ["day", "week", "month"]}


def test_only_answer_submission_requires_idempotency_key(openapi_document: dict) -> None:
    for (path, method), operation in operations(openapi_document).items():
        declared = parameters(openapi_document, operation)
        if operation["operationId"] == "submitAnswer":
            key = declared[("Idempotency-Key", "header")]
            assert key["required"] is True
            assert key["schema"] == {"type": "string", "minLength": 1, "maxLength": 200}
        else:
            assert ("Idempotency-Key", "header") not in declared, f"{method} {path}"


def test_state_changing_operations_use_agreed_methods(openapi_document: dict) -> None:
    paths = openapi_document["paths"]

    # Reserving a card changes state and must not be a safe/idempotent method.
    assert set(paths["/sessions/{sessionId}/next-card"]) == {"post"}
    # Rating is keyed by card and idempotent for the same value.
    assert set(paths["/cards/{cardId}/rating"]) == {"put"}
    assert set(paths["/cards/{cardId}/answer"]) == {"post"}
    # Reading the daily batch never creates it.
    assert set(paths["/daily-batch"]) == {"get"}
    assert set(paths["/filters"]) == {"get"}
    assert set(paths["/sessions"]) == {"get", "post"}


@pytest.mark.parametrize("operation_id", sorted(SUCCESS_SCHEMAS))
def test_success_response_media_type_and_schema(openapi_document: dict, operation_id: str) -> None:
    status, schema_ref = SUCCESS_SCHEMAS[operation_id]
    response = operation_by_id(openapi_document, operation_id)["responses"][status]

    assert set(response["content"]) == {"application/json"}
    assert response["content"]["application/json"]["schema"] == {"$ref": schema_ref}


def test_list_sessions_success_response(openapi_document: dict) -> None:
    response = operation_by_id(openapi_document, "listSessions")["responses"]["200"]
    schema = response["content"]["application/json"]["schema"]

    assert set(response["content"]) == {"application/json"}
    assert schema["required"] == ["items"]
    assert schema["properties"]["items"]["items"] == {
        "$ref": "#/components/schemas/SessionSummary"
    }


@pytest.mark.parametrize("operation_id", sorted(EXTRA_PARAMETERS))
def test_request_bodies(openapi_document: dict, operation_id: str) -> None:
    operation = operation_by_id(openapi_document, operation_id)

    if operation_id not in REQUEST_BODIES:
        assert "requestBody" not in operation
        return
    body = operation["requestBody"]
    assert body["required"] is True
    assert set(body["content"]) == {"application/json"}
    assert body["content"]["application/json"]["schema"] == {
        "$ref": REQUEST_BODIES[operation_id]
    }


def test_error_statuses_use_shared_problem_responses(openapi_document: dict) -> None:
    for (path, method), operation in operations(openapi_document).items():
        for status, response in operation["responses"].items():
            if status.startswith("2"):
                continue
            assert response == {"$ref": ERROR_RESPONSE_REFS[status]}, f"{method} {path} {status}"


@pytest.mark.parametrize("name", sorted(ref.rsplit("/", 1)[1] for ref in ERROR_RESPONSE_REFS.values()))
def test_error_responses_use_problem_json(openapi_document: dict, name: str) -> None:
    response = openapi_document["components"]["responses"][name]

    assert set(response["content"]) == {"application/problem+json"}
    assert response["content"]["application/problem+json"]["schema"] == {
        "$ref": "#/components/schemas/Problem"
    }


def test_component_responses_are_exactly_the_error_set(openapi_document: dict) -> None:
    assert set(openapi_document["components"]["responses"]) == {
        ref.rsplit("/", 1)[1] for ref in ERROR_RESPONSE_REFS.values()
    }
