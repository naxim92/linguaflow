"""Structured JSON logging and per-request access records.

``configure_logging`` (called by the ASGI entry point ``decks_api.main``, not
by ``create_app``) renders every record as one JSON line on stdout:
``timestamp``, ``level``, ``logger``, ``module``, ``message``, ``request_id``
plus whitelisted structured attributes passed through ``extra``. Uvicorn's
own loggers are routed through the same handler; its access logger is
disabled because ``RequestLoggingMiddleware`` writes a richer one.

``RequestLoggingMiddleware`` assigns the request ID (a supplied
``X-Request-Id`` of 1..200 characters, otherwise a random UUID), stores it on
``request.state.request_id`` so Problem Details responses use the same value,
exposes it to every record logged during the request, and logs one
``decks_api.access`` record with method, path (never the query string),
status, duration and the Problem Details code, if any.

Request/response bodies, query strings, headers and connection strings are
never logged.
"""

from __future__ import annotations

import contextvars
import json
import logging
import sys
import time
import uuid
from datetime import UTC, datetime
from typing import IO, Any

from starlette.types import ASGIApp, Message, Receive, Scope, Send

ACCESS_LOGGER = "decks_api.access"

_request_id: contextvars.ContextVar[str | None] = contextvars.ContextVar("decks_request_id", default=None)

# Structured attributes that may appear in log output. Anything else passed via
# ``extra`` is dropped, so arbitrary values cannot leak into logs by accident.
_EXTRA_FIELDS = (
    "http_method",
    "http_path",
    "http_status",
    "duration_ms",
    "problem_code",
    "path",
    "error_type",
)


def current_request_id() -> str | None:
    """The request ID of the request being handled, if any."""
    return _request_id.get()


def resolve_request_id(supplied: str | None) -> str:
    """A supplied ``X-Request-Id`` of 1..200 characters, else a new UUID."""
    if supplied and len(supplied) <= 200:
        return supplied
    return str(uuid.uuid4())


class JsonFormatter(logging.Formatter):
    """Render a record as a single-line JSON object."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds").replace(
                "+00:00", "Z"
            ),
            "level": record.levelname,
            "logger": record.name,
            "module": record.module,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", None) or current_request_id(),
        }
        for name in _EXTRA_FIELDS:
            value = getattr(record, name, None)
            if value is not None:
                payload[name] = value
        if record.exc_info and record.exc_info[0] is not None:
            payload["exc_type"] = record.exc_info[0].__name__
            payload["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level: str = "INFO", stream: IO[str] | None = None) -> None:
    """Send all records, including Uvicorn's, to ``stream`` (stdout) as JSON."""
    handler = logging.StreamHandler(stream if stream is not None else sys.stdout)
    handler.setFormatter(JsonFormatter())

    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)

    for name in ("uvicorn", "uvicorn.error"):
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.propagate = True
        logger.setLevel(level)
    # Replaced by the decks_api.access record (Uvicorn's includes query strings).
    access = logging.getLogger("uvicorn.access")
    access.handlers.clear()
    access.propagate = False
    access.disabled = True


class RequestLoggingMiddleware:
    """Pure ASGI middleware: request ID assignment and one access record per request."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self.logger = logging.getLogger(ACCESS_LOGGER)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        supplied = None
        for key, value in scope.get("headers", ()):
            if key == b"x-request-id":
                supplied = value.decode("latin-1")
                break
        request_id = resolve_request_id(supplied)
        state = scope.setdefault("state", {})
        state["request_id"] = request_id
        token = _request_id.set(request_id)

        status = 500
        started = time.perf_counter()

        async def send_wrapper(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception:
            status = 500
            raise
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 3)
            level = logging.WARNING if status >= 500 else logging.INFO
            self.logger.log(
                level,
                "%s %s %s",
                scope.get("method"),
                scope.get("path"),
                status,
                extra={
                    "request_id": request_id,
                    "http_method": scope.get("method"),
                    "http_path": scope.get("path"),
                    "http_status": status,
                    "duration_ms": duration_ms,
                    "problem_code": state.get("problem_code"),
                },
            )
            _request_id.reset(token)
