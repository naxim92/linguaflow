"""ASGI entry point ``decks_api.main:app`` (backend-launch-handoff.md, work 2, 6).

Imports the entry point in a fresh interpreter, exactly as Uvicorn does, with
settings coming only from the environment, and checks the JSON lines it writes
to stdout. Without ``DECKS_DATABASE_URL`` the app starts: liveness is ``200``
and readiness stays ``503``.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("decks_api", reason="Decks backend dependencies not installed")
pytest.importorskip("httpx2", reason="TestClient requires httpx2")

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"

SCRIPT = """
import json
from fastapi.testclient import TestClient
import decks_api.main as main

with TestClient(main.app) as client:
    live = client.get("/health/live")
    ready = client.get("/health/ready")
    ctx = client.get("/api/v1/decks/daily-batch")
print("RESULT " + json.dumps({
    "live": live.status_code,
    "ready": ready.status_code,
    "ready_code": ready.json()["code"],
    "context_status": ctx.status_code,
    "context_code": ctx.json()["code"],
}))
"""


def _run(extra_env: dict[str, str]) -> tuple[dict, list[dict], str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("DECKS_")}
    env.update(extra_env)
    env["PYTHONPATH"] = str(BACKEND_DIR)
    completed = subprocess.run(
        [sys.executable, "-c", SCRIPT], env=env, capture_output=True, text=True, timeout=60, check=False
    )
    assert completed.returncode == 0, completed.stderr
    result: dict | None = None
    logs: list[dict] = []
    for line in completed.stdout.splitlines():
        if line.startswith("RESULT "):
            result = json.loads(line.removeprefix("RESULT "))
        else:
            logs.append(json.loads(line))  # every other stdout line is a JSON log record
    assert result is not None, completed.stdout
    return result, logs, completed.stdout + completed.stderr


def test_starts_without_database_live_but_not_ready() -> None:
    result, logs, _ = _run({"DECKS_LOG_LEVEL": "INFO"})

    assert result["live"] == 200
    assert result["ready"] == 503
    assert result["ready_code"] == "DEPENDENCY_UNAVAILABLE"
    # No dev mode: missing learner context is rejected as before.
    assert (result["context_status"], result["context_code"]) == (400, "INVALID_CONTEXT")
    access = [line for line in logs if line["logger"] == "decks_api.access"]
    assert [line["http_path"] for line in access] == ["/health/live", "/health/ready", "/api/v1/decks/daily-batch"]
    assert all(line["request_id"] for line in access)


def test_dev_mode_and_dsn_from_environment_without_leaking_dsn() -> None:
    result, logs, output = _run(
        {
            "DECKS_DATABASE_URL": "postgresql://decks_app:entry-secret@127.0.0.1:1/decks_api_dev",
            "DECKS_DEV_CONTEXT": "true",
            "DECKS_LOG_LEVEL": "DEBUG",
        }
    )

    assert result["live"] == 200
    assert result["ready"] == 503
    # Dev context passes; the unreachable database yields 503.
    assert (result["context_status"], result["context_code"]) == (503, "DEPENDENCY_UNAVAILABLE")
    assert logs
    assert "entry-secret" not in output


def test_invalid_settings_fail_startup() -> None:
    env = {k: v for k, v in os.environ.items() if not k.startswith("DECKS_")}
    env.update({"PYTHONPATH": str(BACKEND_DIR), "DECKS_LOG_LEVEL": "LOUD"})
    completed = subprocess.run(
        [sys.executable, "-c", "import decks_api.main"], env=env, capture_output=True, text=True, timeout=60, check=False
    )

    assert completed.returncode != 0
    assert "DECKS_LOG_LEVEL" in completed.stderr
