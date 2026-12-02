"""Fixtures for in-process HTTP API tests of the Decks backend (D-024, D-025).

Every test collected under ``tests/api`` is marked ``api``. Tests call the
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
``get_db_connection`` yields the test's ``db_connection`` (root conftest), so
requests run inside the same per-test transaction as fixtures and the seed
data, and that transaction is rolled back after the client closes. Tests using
it are marked ``postgres`` automatically.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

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
    "X-Device-Timezone": "Europe/Belgrade",
    "X-Local-Date": "2026-12-01",
}
"""Common test context headers from docs/modules/decks/api-test-plan.md."""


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
def dependency_overrides() -> dict[Callable[..., Any], Callable[..., Any]]:
    """FastAPI dependency overrides applied to the app for one test.

    Keys are dependencies from ``decks_api.dependencies`` (``get_clock``,
    ``get_db_connection``). Empty by default: no fake providers are installed.
    """
    return {}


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
