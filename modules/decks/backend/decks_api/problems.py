"""RFC 9457 Problem Details responses for the Decks API.

Every error leaves the API as ``application/problem+json`` with the stable
Decks ``code`` and a ``request_id`` for log correlation: the same ID that
``RequestLoggingMiddleware`` attaches to every log record of the request. Clients branch on
HTTP status and ``code``; ``detail`` is human-readable only. Responses never
contain SQL, stack traces or stored user data.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from decks_api.logging_config import resolve_request_id

logger = logging.getLogger("decks_api")

PROBLEM_MEDIA_TYPE = "application/problem+json"

_TITLES = {
    400: "Bad Request",
    401: "Unauthorized",
    403: "Forbidden",
    404: "Not Found",
    405: "Method Not Allowed",
    409: "Conflict",
    422: "Unprocessable Content",
    500: "Internal Server Error",
    503: "Service Unavailable",
}


@dataclass
class FieldError:
    field: str
    code: str
    message: str


@dataclass
class DecksError(Exception):
    """A domain or request error rendered as Problem Details."""

    status: int
    code: str
    detail: str
    errors: list[FieldError] = field(default_factory=list)

    def __str__(self) -> str:  # pragma: no cover - diagnostic only
        return f"{self.status} {self.code}: {self.detail}"


def invalid_context(errors: list[FieldError]) -> DecksError:
    return DecksError(400, "INVALID_CONTEXT", "Request context headers are missing or malformed.", errors)


def invalid_filter(detail: str, errors: list[FieldError] | None = None) -> DecksError:
    return DecksError(400, "INVALID_FILTER", detail, errors or [])


def validation_error(errors: list[FieldError], detail: str = "Request fields failed validation.") -> DecksError:
    return DecksError(422, "VALIDATION_ERROR", detail, errors)


def session_not_found() -> DecksError:
    return DecksError(404, "SESSION_NOT_FOUND", "Session does not exist.")


def card_not_found() -> DecksError:
    return DecksError(404, "CARD_NOT_FOUND", "Card does not exist.")


def conflict(code: str, detail: str) -> DecksError:
    return DecksError(409, code, detail)


def _request_id(request: Request) -> str:
    """The request ID assigned by ``RequestLoggingMiddleware`` (shared with logs)."""
    assigned = getattr(request.state, "request_id", None)
    if assigned:
        return assigned
    request_id = resolve_request_id(request.headers.get("X-Request-Id"))
    request.state.request_id = request_id
    return request_id


def problem_response(
    request: Request,
    status: int,
    code: str,
    detail: str,
    errors: list[FieldError] | None = None,
    request_id: str | None = None,
) -> JSONResponse:
    body: dict[str, Any] = {
        "type": "about:blank",
        "title": _TITLES.get(status, "Error"),
        "status": status,
        "detail": detail,
        "code": code,
        "request_id": request_id or _request_id(request),
        "instance": request.url.path,
    }
    # Read by RequestLoggingMiddleware for the access record.
    request.state.problem_code = code
    if errors:
        body["errors"] = [{"field": e.field, "code": e.code, "message": e.message} for e in errors]
    return JSONResponse(body, status_code=status, media_type=PROBLEM_MEDIA_TYPE)


def _validation_field(location: tuple[Any, ...]) -> str:
    parts = [str(part) for part in location]
    if parts and parts[0] in {"body", "query", "path", "header"}:
        parts = parts[1:]
    return ".".join(parts) or "body"


def install_problem_handlers(app: FastAPI) -> None:
    """Register exception handlers that render every error as Problem Details."""

    @app.exception_handler(DecksError)
    def _decks_error(request: Request, error: DecksError) -> JSONResponse:
        return problem_response(request, error.status, error.code, error.detail, error.errors)

    @app.exception_handler(RequestValidationError)
    def _request_validation(request: Request, error: RequestValidationError) -> JSONResponse:
        errors = [
            FieldError(_validation_field(tuple(item.get("loc", ()))), str(item.get("type", "invalid")), item.get("msg", ""))
            for item in error.errors()
        ]
        return problem_response(request, 422, "VALIDATION_ERROR", "Request fields failed validation.", errors)

    @app.exception_handler(StarletteHTTPException)
    def _http_error(request: Request, error: StarletteHTTPException) -> JSONResponse:
        code = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}.get(error.status_code, "HTTP_ERROR")
        return problem_response(request, error.status_code, code, str(error.detail))

    try:
        import psycopg
    except ImportError:  # pragma: no cover - psycopg is a backend dependency
        psycopg = None  # type: ignore[assignment]

    if psycopg is not None:

        @app.exception_handler(psycopg.OperationalError)
        def _dependency_unavailable(request: Request, error: Exception) -> JSONResponse:
            request_id = _request_id(request)
            logger.warning(
                "decks dependency unavailable",
                extra={"request_id": request_id, "path": request.url.path, "error_type": type(error).__name__},
            )
            return problem_response(
                request,
                503,
                "DEPENDENCY_UNAVAILABLE",
                "Persistence is unavailable; the request was not saved. Retry later.",
                request_id=request_id,
            )

    from decks_api.dependencies import DatabaseNotConfiguredError

    @app.exception_handler(DatabaseNotConfiguredError)
    def _database_not_configured(request: Request, error: DatabaseNotConfiguredError) -> JSONResponse:
        request_id = _request_id(request)
        logger.error("decks database not configured", extra={"request_id": request_id, "path": request.url.path})
        return problem_response(
            request,
            503,
            "DEPENDENCY_UNAVAILABLE",
            "Persistence is not configured; the request was not saved.",
            request_id=request_id,
        )

    @app.exception_handler(Exception)
    def _unexpected(request: Request, error: Exception) -> JSONResponse:
        request_id = _request_id(request)
        logger.exception("decks unexpected error", extra={"request_id": request_id, "path": request.url.path})
        return problem_response(
            request, 500, "INTERNAL_ERROR", "An unexpected error occurred.", request_id=request_id
        )
