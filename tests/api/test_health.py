"""Health and readiness probes (backend.md: "Provide health/readiness behavior
that distinguishes service availability from database readiness").

Operational probes live at the application root, outside the versioned Decks
client contract (`/api/v1/decks`), and need no learner context headers.
"""

from __future__ import annotations

LIVE = "/health/live"
READY = "/health/ready"


def _assert_problem(response, status: int, code: str) -> dict:
    assert response.status_code == status, response.text
    assert response.headers["content-type"].split(";")[0] == "application/problem+json"
    body = response.json()
    assert body["status"] == status
    assert body["code"] == code
    assert body["request_id"]
    return body


def test_liveness_needs_no_database_or_context(client):
    response = client.get(LIVE, headers={"X-User-Id": ""})

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_liveness_stays_up_when_database_is_unreachable(postgres_client, unreachable_database):
    with unreachable_database():
        response = postgres_client.get(LIVE)

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_when_database_reachable_and_settings_loaded(postgres_client, decks_test_data):
    response = postgres_client.get(READY)

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "checks": {"database": "ok", "settings": "ok"}}


def test_not_ready_without_module_settings(postgres_client):
    """A migrated database without decks_settings cannot serve Decks operations."""
    _assert_problem(postgres_client.get(READY), 503, "NOT_READY")


def test_not_ready_when_database_unreachable(postgres_client, decks_test_data, unreachable_database):
    with unreachable_database():
        _assert_problem(postgres_client.get(READY), 503, "DEPENDENCY_UNAVAILABLE")

    assert postgres_client.get(READY).status_code == 200


def test_not_ready_when_database_not_configured(client):
    """The default app settings have no database_url."""
    _assert_problem(client.get(READY), 503, "DEPENDENCY_UNAVAILABLE")
