"""Fixtures for in-process HTTP API tests of the Decks backend (D-024, D-025).

Every test collected under ``modules/decks/tests/api`` is marked ``api``. Tests call the
FastAPI app built by ``decks_api.create_app`` through a Starlette
``TestClient``; no live server is started.

FastAPI and the backend package are imported lazily inside fixtures so that
collecting this directory does not require them: ``python -m pytest -m
contract`` keeps running with only ``requirements-test.txt`` installed. Tests
that use these fixtures are skipped when the backend dependencies are missing.

Injection points (see ``decks_api.dependencies``):

- ``get_clock`` — the clock provider;
- ``get_db_connection`` — the synchronous psycopg connection provider.

Override the ``dependency_overrides`` fixture (or extend its dict) to replace
them with real infrastructure under test control. Overrides are applied before
the client starts and cleared after it closes, so a fixture providing them is
torn down only after the client has shut down.

``postgres_client`` is the PostgreSQL-backed variant of ``client``: its app's
``get_db_connection`` yields the test's ``db_connection`` (module conftest), so
requests run inside the same per-test transaction as fixtures and the seed
data, and that transaction is rolled back after the client closes. Tests using
it are marked ``postgres`` automatically.
"""

from __future__ import annotations

import socket
import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from openapi_schema_validator import oas31_format_checker

if TYPE_CHECKING:
    import psycopg
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from decks_api import Settings

API_TESTS_DIR = Path(__file__).resolve().parent

DEFAULT_HEADERS: dict[str, str] = {
    "X-User-Id": "test-user-1",
    "X-Learning-Language": "ru",
    "X-Interface-Locale": "en-US",
    "X-CEFR-Level": "B1",
    "X-Device-Timezone": "Europe/Moscow",
    "X-Local-Date": "2026-12-01",
}
"""Common test context headers from docs/modules/decks/api-test-plan.md."""

DEFAULT_NOW = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
"""Default test instant: 12:00 on 2026-12-01 in Europe/Moscow (UTC+3)."""

DECKS_PREFIX = "/api/v1/decks"


class ControllableClock:
    """A clock tests move explicitly; installed as the app's ``get_clock``."""

    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def set(self, iso_instant: str) -> None:
        instant = datetime.fromisoformat(iso_instant)
        assert instant.tzinfo is not None, "test clock instants must be timezone-aware"
        self.now = instant


class OpenApiContract:
    """Checks live responses against docs/modules/decks/openapi.yaml (API-01, API-12).

    For an operation and expected status it asserts that the status is declared
    for that operation, that the media type matches the declared one, and that
    the body validates against the declared schema (with format checking).
    """

    def __init__(self, document: dict, schema_validator: Callable[[str], Any]) -> None:
        self._document = document
        self._schema_validator = schema_validator
        self._operations: dict[str, tuple[str, str]] = {}
        for path, item in document["paths"].items():
            for method, operation in item.items():
                if isinstance(operation, dict) and "operationId" in operation:
                    self._operations[operation["operationId"]] = (method, path)

    def route(self, operation_id: str) -> tuple[str, str]:
        """Return ``(HTTP method, path template)`` of an operation."""
        method, path = self._operations[operation_id]
        return method.upper(), path

    def check(self, operation_id: str, response: Any, expected_status: int) -> Any:
        method, path = self._operations[operation_id]
        assert response.status_code == expected_status, (
            f"{operation_id}: expected HTTP {expected_status}, got {response.status_code}: {response.text}"
        )
        responses = self._document["paths"][path][method]["responses"]
        status_key = str(expected_status)
        assert status_key in responses, f"{operation_id} does not declare HTTP {expected_status}"

        pointer = "/".join(("#/paths", _escape(path), method, "responses", status_key))
        declared = responses[status_key]
        if "$ref" in declared:
            pointer = declared["$ref"]
            declared = self._resolve(pointer)
        (media_type,) = declared["content"]
        actual_media_type = response.headers.get("content-type", "").split(";")[0].strip()
        assert actual_media_type == media_type, (
            f"{operation_id}: expected media type {media_type}, got {actual_media_type!r}"
        )

        body = response.json()
        validator = self._schema_validator(
            f"{pointer}/content/{_escape(media_type)}/schema"
        ).evolve(format_checker=oas31_format_checker)
        errors = sorted(validator.iter_errors(body), key=lambda error: list(error.path))
        assert not errors, f"{operation_id} {expected_status} body violates the contract: " + "; ".join(
            f"{list(error.path)}: {error.message}" for error in errors
        )
        return body

    def _resolve(self, pointer: str) -> dict:
        node: Any = self._document
        for part in pointer.removeprefix("#/").split("/"):
            node = node[part.replace("~1", "/").replace("~0", "~")]
        return node


def _escape(token: str) -> str:
    return token.replace("~", "~0").replace("/", "~1")


class DecksApi:
    """Thin HTTP driver for Decks operations; every response is contract-checked.

    Methods take the expected status (default: the operation's success status)
    and return the parsed body. ``headers`` override the common test context
    for one request. ``problem`` asserts an error response and its stable code.
    """

    def __init__(self, client: TestClient, contract: OpenApiContract) -> None:
        self.client = client
        self.contract = contract

    def call(
        self,
        operation_id: str,
        status: int,
        *,
        path_params: dict[str, str] | None = None,
        params: dict[str, str] | None = None,
        json: Any = None,
        headers: dict[str, str] | None = None,
    ) -> Any:
        method, path = self.contract.route(operation_id)
        url = DECKS_PREFIX + path.format(**(path_params or {}))
        kwargs: dict[str, Any] = {"params": params, "headers": headers}
        if json is not None:
            kwargs["json"] = json
        response = self.client.request(method, url, **kwargs)
        return self.contract.check(operation_id, response, status)

    def problem(self, operation_id: str, status: int, code: str | None, **kwargs: Any) -> dict:
        body = self.call(operation_id, status, **kwargs)
        assert body["status"] == status
        if code is not None:
            assert body["code"] == code, f"expected Problem code {code}, got {body['code']}: {body}"
        return body

    # --- operations -------------------------------------------------------

    def daily_batch(self, status: int = 200, **kwargs: Any) -> dict:
        return self.call("getCurrentDailyBatch", status, **kwargs)

    def filters(self, status: int = 200, **kwargs: Any) -> dict:
        return self.call("getAvailableFilters", status, **kwargs)

    def create_session(self, filters: dict | None = None, status: int = 201, **kwargs: Any) -> dict:
        body = {} if filters is None else {"filters": filters}
        return self.call("createSession", status, json=kwargs.pop("json", body), **kwargs)

    def list_sessions(self, status: int = 200, **kwargs: Any) -> dict:
        return self.call("listSessions", status, **kwargs)

    def get_session(self, session_id: str, status: int = 200, **kwargs: Any) -> dict:
        return self.call("getSession", status, path_params={"sessionId": session_id}, **kwargs)

    def next_card(self, session_id: str, status: int = 200, **kwargs: Any) -> dict:
        return self.call("reserveNextCard", status, path_params={"sessionId": session_id}, **kwargs)

    def reserve_card(self, session_id: str, **kwargs: Any) -> dict:
        """Reserve the next card and assert that one was assigned."""
        result = self.next_card(session_id, **kwargs)
        assert result["kind"] == "card", f"expected a card, got {result}"
        return result["card"]

    def answer(
        self,
        card_id: str,
        answer: str,
        *,
        key: str | None = None,
        status: int = 200,
        headers: dict[str, str] | None = None,
        **kwargs: Any,
    ) -> dict:
        request_headers = {"Idempotency-Key": key or str(uuid.uuid4()), **(headers or {})}
        return self.call(
            "submitAnswer",
            status,
            path_params={"cardId": card_id},
            json=kwargs.pop("json", {"answer": answer}),
            headers=request_headers,
            **kwargs,
        )

    def rate(self, card_id: str, value: Any, status: int = 200, **kwargs: Any) -> dict:
        return self.call(
            "setCardDifficultyRating",
            status,
            path_params={"cardId": card_id},
            json=kwargs.pop("json", {"value": value}),
            **kwargs,
        )

    def progress(self, period: str, status: int = 200, **kwargs: Any) -> dict:
        return self.call("getProgress", status, params={"period": period}, **kwargs)

    def practice(
        self, session_id: str, answer: str, rating: int | None = 3, **kwargs: Any
    ) -> tuple[dict, dict]:
        """Reserve a card, answer it, and (unless ``rating`` is None) rate it."""
        card = self.reserve_card(session_id, **kwargs)
        assessment = self.answer(card["id"], answer, **kwargs)
        if rating is not None:
            self.rate(card["id"], rating, **kwargs)
        return card, assessment


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if item.path.is_relative_to(API_TESTS_DIR):
            item.add_marker(pytest.mark.api)


@pytest.fixture
def common_headers() -> dict[str, str]:
    """Default context headers sent with every request.

    Override this fixture, or mutate the returned copy before the client is
    created, to change or remove a header for a scenario. Per-request values
    can also be passed through ``headers=`` on a client call.
    """
    return dict(DEFAULT_HEADERS)


@pytest.fixture
def app_settings() -> Settings:
    """Settings passed to the app factory; no database is configured by default."""
    decks_api = pytest.importorskip("decks_api", reason="Decks backend dependencies not installed")
    return decks_api.Settings()


@pytest.fixture
def test_clock() -> ControllableClock:
    """The clock the app uses in API tests; starts at ``DEFAULT_NOW``."""
    return ControllableClock(DEFAULT_NOW)


@pytest.fixture
def dependency_overrides(test_clock: ControllableClock) -> dict[Callable[..., Any], Callable[..., Any]]:
    """FastAPI dependency overrides applied to the app for one test.

    Keys are dependencies from ``decks_api.dependencies`` (``get_clock``,
    ``get_db_connection``). By default only the clock is replaced, by
    ``test_clock`` (real time under test control, per api-test-plan.md); no
    fake domain providers are installed.
    """
    decks_api = pytest.importorskip("decks_api", reason="Decks backend dependencies not installed")
    return {decks_api.get_clock: lambda: test_clock}


@pytest.fixture
def app(
    app_settings: Settings,
    dependency_overrides: dict[Callable[..., Any], Callable[..., Any]],
) -> Iterator[FastAPI]:
    """The Decks app built through the factory, with test overrides applied."""
    pytest.importorskip("fastapi", reason="Decks backend dependencies not installed")
    from decks_api import create_app

    application = create_app(app_settings)
    application.dependency_overrides.update(dependency_overrides)
    yield application
    application.dependency_overrides.clear()


@pytest.fixture
def client(app: FastAPI, common_headers: dict[str, str]) -> Iterator[TestClient]:
    """In-process client; used as a context manager so startup/shutdown run per test."""
    pytest.importorskip("httpx2", reason="TestClient requires httpx2")
    from fastapi.testclient import TestClient

    with TestClient(app, headers=common_headers) as test_client:
        yield test_client


@pytest.fixture
def postgres_app(
    app_settings: Settings,
    dependency_overrides: dict[Callable[..., Any], Callable[..., Any]],
    db_connection: psycopg.Connection,
) -> Iterator[FastAPI]:
    """The Decks app whose database dependency shares the test transaction.

    Depends on ``db_connection``, so it is torn down (and the client before
    it) before that fixture rolls the transaction back.
    """
    pytest.importorskip("fastapi", reason="Decks backend dependencies not installed")
    from decks_api import create_app, get_db_connection

    def shared_test_connection() -> Iterator[psycopg.Connection]:
        # The test owns the transaction: no commit, rollback or close here.
        yield db_connection

    application = create_app(app_settings)
    application.dependency_overrides.update(dependency_overrides)
    application.dependency_overrides[get_db_connection] = shared_test_connection
    yield application
    application.dependency_overrides.clear()


@pytest.fixture
def postgres_client(postgres_app: FastAPI, common_headers: dict[str, str]) -> Iterator[TestClient]:
    """In-process client for ``postgres_app``; closes before the rollback."""
    pytest.importorskip("httpx2", reason="TestClient requires httpx2")
    from fastapi.testclient import TestClient

    with TestClient(postgres_app, headers=common_headers) as test_client:
        yield test_client


# ---------------------------------------------------------------------------
# Behavior-test helpers
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session")
def openapi_contract(openapi_document: dict, schema_validator: Callable[[str], Any]) -> OpenApiContract:
    return OpenApiContract(openapi_document, schema_validator)


@pytest.fixture
def decks(
    postgres_client: TestClient,
    openapi_contract: OpenApiContract,
    decks_test_data: Any,
) -> DecksApi:
    """Contract-checked driver over ``postgres_client`` with the controlled seed loaded."""
    return DecksApi(postgres_client, openapi_contract)


@pytest.fixture
def row_count(db_connection: psycopg.Connection) -> Callable[[str], int]:
    """Row count of a ``decks`` table, read inside the test's transaction."""

    def count(table: str) -> int:
        assert table.isidentifier(), table
        return db_connection.execute(f"SELECT count(*) FROM decks.{table}").fetchone()[0]

    return count


def _closed_local_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@pytest.fixture
def unreachable_database(postgres_app: FastAPI) -> Callable[[], AbstractContextManager[None]]:
    """Make persistence unavailable for the requests issued inside the context.

    Replaces the app's connection provider with one that really connects to a
    closed local port (psycopg raises ``OperationalError``), then restores the
    shared test connection. Used for CT-27.
    """
    from decks_api import get_db_connection

    dsn = f"host=127.0.0.1 port={_closed_local_port()} dbname=decks_api_test connect_timeout=2"

    def unavailable_connection() -> Iterator[psycopg.Connection]:
        import psycopg

        with psycopg.connect(dsn) as connection:
            yield connection

    @contextmanager
    def outage() -> Iterator[None]:
        shared = postgres_app.dependency_overrides[get_db_connection]
        postgres_app.dependency_overrides[get_db_connection] = unavailable_connection
        try:
            yield
        finally:
            postgres_app.dependency_overrides[get_db_connection] = shared

    return outage
