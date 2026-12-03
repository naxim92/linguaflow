"""FastAPI application factory for the Decks module."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from decks_api.dependencies import Settings
from decks_api.health import router as health_router
from decks_api.logging_config import RequestLoggingMiddleware
from decks_api.problems import install_problem_handlers
from decks_api.router import DECKS_PREFIX, router

CORS_METHODS = ("GET", "POST", "PUT")
"""HTTP methods used by the Decks contract and the health probes."""

CORS_HEADERS = (
    "Content-Type",
    "Idempotency-Key",
    "X-Request-Id",
    "X-User-Id",
    "X-Learning-Language",
    "X-Interface-Locale",
    "X-CEFR-Level",
    "X-Device-Timezone",
    "X-Local-Date",
)
"""Request headers a browser client may send cross-origin (OpenAPI parameters)."""


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the Decks FastAPI application.

    Performs no network or database access; the Decks router is mounted under
    ``/api/v1/decks`` and every error is rendered as Problem Details. The
    operational probes ``/health/live`` and ``/health/ready`` are mounted at
    the application root, outside the versioned client contract. ``settings`` is stored on ``app.state.settings``. The
    clock and database connection are provided by the dependencies in
    ``decks_api.dependencies`` and can be replaced through
    ``app.dependency_overrides``. ``RequestLoggingMiddleware`` assigns each
    request its ID and writes one access log record; global logging handlers
    are configured by the entry point (``decks_api.main``), not here.
    """
    app = FastAPI(title="Decks API")
    app.state.settings = settings if settings is not None else Settings()
    install_problem_handlers(app)
    app.add_middleware(RequestLoggingMiddleware)
    if app.state.settings.cors_allowed_origins:
        # Outermost, so Problem Details and probe responses carry CORS headers
        # too. Only the explicit allowlist; no credentials (no cookies/auth).
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(app.state.settings.cors_allowed_origins),
            allow_methods=list(CORS_METHODS),
            allow_headers=list(CORS_HEADERS),
            expose_headers=["X-Request-Id"],
            allow_credentials=False,
            max_age=600,
        )
    app.include_router(router, prefix=DECKS_PREFIX)
    app.include_router(health_router)
    return app
