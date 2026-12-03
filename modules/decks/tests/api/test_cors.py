"""Explicit browser CORS allowlist for a separately served frontend.

The Compose ``web`` service is served from its own origin (for example
``http://localhost:8080``) and calls the published API origin directly, so the
API must answer CORS preflights for the allowlisted origins only. Without an
allowlist no CORS headers are sent (same-origin/proxied use is unchanged).
"""

from __future__ import annotations

import pytest

decks_api = pytest.importorskip("decks_api", reason="Decks backend dependencies not installed")

from decks_api.settings import Settings  # noqa: E402

WEB_ORIGIN = "http://localhost:8080"
OTHER_ORIGIN = "http://evil.example"
LIVE = "/health/live"
FILTERS = "/api/v1/decks/filters"
CONTEXT_HEADERS = (
    "content-type, idempotency-key, x-user-id, x-learning-language, "
    "x-interface-locale, x-cefr-level, x-device-timezone, x-local-date"
)


def _preflight(client, origin: str, method: str = "POST", headers: str = CONTEXT_HEADERS):
    return client.options(
        "/api/v1/decks/sessions",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": headers,
        },
    )


class TestWithAllowlist:
    @pytest.fixture
    def app_settings(self) -> Settings:
        return Settings(cors_allowed_origins=(WEB_ORIGIN,))

    def test_preflight_from_allowed_origin_permits_context_headers(self, client):
        response = _preflight(client, WEB_ORIGIN)

        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == WEB_ORIGIN
        assert "POST" in response.headers["access-control-allow-methods"]
        allowed = response.headers["access-control-allow-headers"].lower()
        for header in CONTEXT_HEADERS.split(", "):
            assert header in allowed
        assert "access-control-allow-credentials" not in response.headers

    @pytest.mark.parametrize("method", ["GET", "PUT"])
    def test_preflight_allows_contract_methods(self, client, method):
        response = _preflight(client, WEB_ORIGIN, method=method)

        assert response.status_code == 200
        assert method in response.headers["access-control-allow-methods"]

    def test_preflight_from_other_origin_is_rejected(self, client):
        response = _preflight(client, OTHER_ORIGIN)

        assert response.status_code == 400
        assert "access-control-allow-origin" not in response.headers

    def test_simple_response_carries_allowed_origin(self, client):
        response = client.get(LIVE, headers={"Origin": WEB_ORIGIN})

        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == WEB_ORIGIN

    def test_problem_responses_are_readable_by_the_allowed_origin(self, client):
        """Error bodies (Problem Details) must reach the browser app too."""
        response = client.get(FILTERS, headers={"Origin": WEB_ORIGIN})

        assert response.status_code >= 400
        assert response.headers["content-type"].startswith("application/problem+json")
        assert response.headers["access-control-allow-origin"] == WEB_ORIGIN

    def test_other_origin_gets_no_cors_headers(self, client):
        response = client.get(LIVE, headers={"Origin": OTHER_ORIGIN})

        assert response.status_code == 200
        assert "access-control-allow-origin" not in response.headers


def test_no_cors_headers_without_allowlist(client):
    response = client.get(LIVE, headers={"Origin": WEB_ORIGIN})

    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers
    assert _preflight(client, WEB_ORIGIN).headers.get("access-control-allow-origin") is None
