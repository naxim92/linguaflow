"""FastAPI application factory for the Decks module."""

from fastapi import FastAPI

from decks_api.dependencies import Settings
from decks_api.router import DECKS_PREFIX, router


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the Decks FastAPI application.

    Performs no network or database access; the Decks router is mounted under
    ``/api/v1/decks``. ``settings`` is stored on ``app.state.settings``. The
    clock and database connection are provided by the dependencies in
    ``decks_api.dependencies`` and can be replaced through
    ``app.dependency_overrides``.
    """
    app = FastAPI(title="Decks API")
    app.state.settings = settings if settings is not None else Settings()
    app.include_router(router, prefix=DECKS_PREFIX)
    return app
