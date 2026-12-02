"""FastAPI application factory for the Decks module."""

from fastapi import FastAPI

from decks_api.dependencies import Settings
from decks_api.health import router as health_router
from decks_api.logging_config import RequestLoggingMiddleware
from decks_api.problems import install_problem_handlers
from decks_api.router import DECKS_PREFIX, router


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
    app.include_router(router, prefix=DECKS_PREFIX)
    app.include_router(health_router)
    return app
