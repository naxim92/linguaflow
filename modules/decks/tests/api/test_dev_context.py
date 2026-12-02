"""Explicitly enabled dev-only learner context (backend-launch-handoff.md, work 5).

With ``Settings.dev_context`` set, requests without learner context headers
use the fixed dev identity and context; the local date is derived from the
effective timezone and the app clock. A supplied ``X-User-Id`` never changes
the dev identity; the other context headers may be overridden by explicit
request values (still validated). Without dev mode the existing header
validation is unchanged.

The ``context_probe`` route is added to the app under test only to observe the
resolved ``RequestContext``; it uses the real ``get_request_context``
dependency and returns no domain data.
"""

from __future__ import annotations

from typing import Annotated, Any

import pytest

decks_api = pytest.importorskip("decks_api", reason="Decks backend dependencies not installed")

from fastapi import Depends  # noqa: E402

from decks_api.context import RequestContext, get_request_context  # noqa: E402
from decks_api.settings import DevContext, Settings  # noqa: E402

PROBE = "/_test/context"


def _install_probe(application: Any) -> None:
    @application.get(PROBE)
    def context_probe(ctx: Annotated[RequestContext, Depends(get_request_context)]) -> dict[str, str]:
        return {
            "user_id": ctx.user_id,
            "learning_language": ctx.learning_language,
            "interface_locale": ctx.interface_locale,
            "cefr_level": ctx.cefr_level,
            "timezone": ctx.timezone,
            "local_date": ctx.local_date.isoformat(),
        }


@pytest.fixture
def common_headers() -> dict[str, str]:
    """No learner context headers by default in this module."""
    return {}


@pytest.fixture
def app_settings() -> Settings:
    return Settings(dev_context=DevContext())


@pytest.fixture
def app(app, test_clock):  # noqa: F811 - extends the shared fixture
    _install_probe(app)
    return app


def test_dev_mode_supplies_fixed_identity_and_context(client, test_clock) -> None:
    # 23:30 UTC on 2026-12-01 is already 02:30 on 2026-12-02 in Europe/Moscow (UTC+3).
    test_clock.set("2026-12-01T23:30:00+00:00")

    response = client.get(PROBE)

    assert response.status_code == 200, response.text
    assert response.json() == {
        "user_id": "local-dev-user",
        "learning_language": "en",
        "interface_locale": "ru-RU",
        "cefr_level": "A1",
        "timezone": "Europe/Moscow",
        "local_date": "2026-12-02",
    }


def test_dev_mode_ignores_supplied_user_id(client) -> None:
    response = client.get(PROBE, headers={"X-User-Id": "someone-else"})

    assert response.status_code == 200, response.text
    assert response.json()["user_id"] == "local-dev-user"


def test_dev_mode_ignores_invalid_supplied_user_id(client) -> None:
    response = client.get(PROBE, headers={"X-User-Id": ""})

    assert response.status_code == 200, response.text
    assert response.json()["user_id"] == "local-dev-user"


def test_dev_mode_accepts_explicit_context_overrides(client, test_clock) -> None:
    test_clock.set("2026-12-01T23:30:00+00:00")

    response = client.get(
        PROBE,
        headers={
            "X-Learning-Language": "tr",
            "X-Interface-Locale": "en-US",
            "X-CEFR-Level": "B2",
            # Only Europe/Moscow is used as a concrete timezone in this repository;
            # an explicit header is accepted and drives the computed local date.
            "X-Device-Timezone": "Europe/Moscow",
        },
    )

    assert response.status_code == 200, response.text
    assert response.json() == {
        "user_id": "local-dev-user",
        "learning_language": "tr",
        "interface_locale": "en-US",
        "cefr_level": "B2",
        "timezone": "Europe/Moscow",
        # 23:30 UTC on 2026-12-01 is 02:30 on 2026-12-02 in Europe/Moscow (UTC+3).
        "local_date": "2026-12-02",
    }


def test_dev_mode_accepts_explicit_local_date(client) -> None:
    response = client.get(PROBE, headers={"X-Local-Date": "2026-11-30"})

    assert response.status_code == 200, response.text
    assert response.json()["local_date"] == "2026-11-30"


def test_dev_mode_still_validates_explicit_overrides(client) -> None:
    response = client.get(PROBE, headers={"X-CEFR-Level": "Z9", "X-Device-Timezone": "Mars/Olympus"})

    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "INVALID_CONTEXT"
    assert {error["field"] for error in body["errors"]} == {"X-CEFR-Level", "X-Device-Timezone"}


def test_dev_mode_reaches_decks_operations_without_headers(client) -> None:
    """Context passes; the request then fails only because no database is configured."""
    response = client.get("/api/v1/decks/daily-batch")

    assert response.status_code == 503
    assert response.json()["code"] == "DEPENDENCY_UNAVAILABLE"


class TestWithoutDevMode:
    @pytest.fixture
    def app_settings(self) -> Settings:
        return Settings()

    def test_missing_context_headers_are_still_rejected(self, client) -> None:
        response = client.get(PROBE)

        assert response.status_code == 400
        body = response.json()
        assert body["code"] == "INVALID_CONTEXT"
        assert {error["field"] for error in body["errors"]} == {
            "X-User-Id",
            "X-Learning-Language",
            "X-Interface-Locale",
            "X-CEFR-Level",
            "X-Device-Timezone",
            "X-Local-Date",
        }

    def test_decks_operation_without_headers_is_rejected(self, client) -> None:
        response = client.get("/api/v1/decks/daily-batch")

        assert response.status_code == 400
        assert response.json()["code"] == "INVALID_CONTEXT"

    def test_supplied_user_id_is_used(self, client) -> None:
        headers = {
            "X-User-Id": "real-user",
            "X-Learning-Language": "en",
            "X-Interface-Locale": "ru-RU",
            "X-CEFR-Level": "A1",
            "X-Device-Timezone": "Europe/Moscow",
            "X-Local-Date": "2026-12-01",
        }

        response = client.get(PROBE, headers=headers)

        assert response.status_code == 200, response.text
        assert response.json()["user_id"] == "real-user"


def test_dev_identity_scopes_persisted_sessions(postgres_app, decks_test_data, test_clock) -> None:
    """Sessions are owned by the fixed dev user regardless of a supplied X-User-Id."""
    from fastapi.testclient import TestClient

    postgres_app.state.settings = Settings(dev_context=DevContext(learning_language="ru", interface_locale="en-US", cefr_level="B1"))
    with TestClient(postgres_app) as client:
        created = client.post("/api/v1/decks/sessions", json={}, headers={"X-User-Id": "attacker"})
        assert created.status_code == 201, created.text

        listed = client.get("/api/v1/decks/sessions", headers={"X-User-Id": "another-user"})

    assert listed.status_code == 200, listed.text
    assert created.json()["id"] in {item["id"] for item in listed.json()["items"]}
