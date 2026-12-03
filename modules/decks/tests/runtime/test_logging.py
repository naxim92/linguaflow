"""Structured JSON logs and request-ID correlation (backend-launch-handoff.md, work 6).

- Every log record is rendered as one JSON object with timestamp, level,
  logger, module, message and the request ID of the current request.
- Each HTTP request produces one access record with method, path (no query
  string), status and duration.
- Problem Details responses carry the same ``request_id`` as the log records
  of that request.
- Request bodies (answers), query strings and DSNs are never logged.
"""

from __future__ import annotations

import io
import json
import logging
from collections.abc import Iterator
from typing import Any

import pytest

decks_api = pytest.importorskip("decks_api", reason="Decks backend dependencies not installed")
pytest.importorskip("httpx2", reason="TestClient requires httpx2")

from fastapi.testclient import TestClient  # noqa: E402

from decks_api import create_app  # noqa: E402
from decks_api.logging_config import JsonFormatter, configure_logging  # noqa: E402
from decks_api.settings import DevContext, Settings  # noqa: E402

SECRET_DSN = "postgresql://decks_app:dsn-secret-pw@127.0.0.1:1/decks_api_dev"
SECRET_ANSWER = "my-very-private-answer-text"


def _render(record: logging.LogRecord) -> dict[str, Any]:
    line = JsonFormatter().format(record)
    assert "\n" not in line
    return json.loads(line)


@pytest.fixture
def caplog_all(caplog: pytest.LogCaptureFixture) -> pytest.LogCaptureFixture:
    caplog.set_level(logging.DEBUG)
    return caplog


def _access_records(caplog: pytest.LogCaptureFixture) -> list[dict[str, Any]]:
    return [_render(r) for r in caplog.records if r.name == "decks_api.access"]


def _client(settings: Settings, **kwargs: Any) -> TestClient:
    application = create_app(settings)

    @application.get("/_test/boom")
    def boom() -> None:
        raise RuntimeError("boom")

    return TestClient(application, **kwargs)


def test_formatter_renders_required_fields() -> None:
    logger = logging.getLogger("decks_api.sample")
    record = logger.makeRecord("decks_api.sample", logging.WARNING, __file__, 1, "hello %s", ("world",), None)
    record.request_id = "req-1"

    rendered = _render(record)

    assert rendered["message"] == "hello world"
    assert rendered["level"] == "WARNING"
    assert rendered["logger"] == "decks_api.sample"
    assert rendered["module"] == "test_logging"
    assert rendered["request_id"] == "req-1"
    assert rendered["timestamp"].endswith("Z") or rendered["timestamp"].endswith("+00:00")


def test_formatter_renders_exceptions_as_json() -> None:
    try:
        raise ValueError("bad")
    except ValueError:
        import sys

        record = logging.getLogger("x").makeRecord("x", logging.ERROR, __file__, 1, "failed", (), sys.exc_info())

    rendered = _render(record)

    assert rendered["exc_type"] == "ValueError"
    assert "Traceback" in rendered["exc_info"]


def test_access_record_has_http_attributes_and_request_id(caplog_all) -> None:
    with _client(Settings()) as client:
        response = client.get("/health/live?secret-query=1", headers={"X-Request-Id": "req-abc"})

    assert response.status_code == 200
    (access,) = _access_records(caplog_all)
    assert access["request_id"] == "req-abc"
    assert access["http_method"] == "GET"
    assert access["http_path"] == "/health/live"
    assert access["http_status"] == 200
    assert isinstance(access["duration_ms"], (int, float)) and access["duration_ms"] >= 0
    assert "secret-query" not in json.dumps(access)


def test_generated_request_id_matches_problem_details(caplog_all) -> None:
    with _client(Settings()) as client:
        response = client.get("/health/ready")

    assert response.status_code == 503
    body = response.json()
    (access,) = _access_records(caplog_all)
    assert access["request_id"] == body["request_id"]
    assert access["http_status"] == 503
    assert access["problem_code"] == "DEPENDENCY_UNAVAILABLE"
    # Every record logged during the request carries the same request ID.
    others = [_render(r) for r in caplog_all.records if r.name == "decks_api"]
    assert others and all(record["request_id"] == body["request_id"] for record in others)


def test_unexpected_error_is_correlated(caplog_all) -> None:
    with _client(Settings(), raise_server_exceptions=False) as client:
        response = client.get("/_test/boom", headers={"X-Request-Id": "req-boom"})

    assert response.status_code == 500
    assert response.json()["request_id"] == "req-boom"
    (access,) = _access_records(caplog_all)
    assert access["http_status"] == 500
    assert access["request_id"] == "req-boom"
    errors = [_render(r) for r in caplog_all.records if r.name.startswith("decks_api") and r.levelno >= logging.ERROR]
    assert errors and all(record["request_id"] == "req-boom" for record in errors)


def test_answers_and_dsn_are_not_logged(caplog_all) -> None:
    settings = Settings(database_url=SECRET_DSN, dev_context=DevContext())
    with _client(settings) as client:
        response = client.post(
            "/api/v1/decks/cards/00000000-0000-4000-a000-000000000999/answer",
            json={"answer": SECRET_ANSWER},
            headers={"Idempotency-Key": "k-1"},
        )
        ready = client.get("/health/ready")

    assert response.status_code == 503, response.text
    assert ready.status_code == 503
    rendered = "\n".join(JsonFormatter().format(r) for r in caplog_all.records)
    assert rendered
    assert SECRET_ANSWER not in rendered
    assert "dsn-secret-pw" not in rendered
    assert SECRET_DSN not in rendered


@pytest.fixture
def restore_logging() -> Iterator[None]:
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    watched = {name: logging.getLogger(name) for name in ("uvicorn", "uvicorn.error", "uvicorn.access")}
    saved = {name: (list(lg.handlers), lg.level, lg.propagate, lg.disabled) for name, lg in watched.items()}
    yield
    root.handlers[:] = handlers
    root.setLevel(level)
    for name, lg in watched.items():
        lg.handlers[:], lg.level, lg.propagate, lg.disabled = saved[name]


def test_configure_logging_writes_json_lines_at_level(restore_logging) -> None:
    stream = io.StringIO()
    configure_logging("WARNING", stream=stream)

    logging.getLogger("decks_api.x").info("hidden")
    logging.getLogger("decks_api.x").warning("shown")
    logging.getLogger("uvicorn.error").error("server message")

    lines = [json.loads(line) for line in stream.getvalue().splitlines()]
    assert [line["message"] for line in lines] == ["shown", "server message"]
    assert all(line["request_id"] is None for line in lines)
    assert logging.getLogger("uvicorn.access").disabled
