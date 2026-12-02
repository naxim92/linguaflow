"""Injection points for infrastructure the Decks API depends on (D-025).

Endpoints receive the clock and the database connection through these FastAPI
dependencies. Tests replace them with ``app.dependency_overrides`` to supply
real infrastructure under test control (a fixed clock, a connection bound to a
per-test transaction); they never supply fake domain results.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from fastapi import Request

if TYPE_CHECKING:
    import psycopg

Clock = Callable[[], datetime]
"""Returns the current instant as a timezone-aware ``datetime``."""


@dataclass(frozen=True)
class Settings:
    """Application settings passed to ``create_app``.

    ``database_url`` is a libpq connection string used by the default
    connection provider; ``None`` means no database is configured.
    """

    database_url: str | None = None


class DatabaseNotConfiguredError(RuntimeError):
    """The app was built without ``Settings.database_url``."""


def system_clock() -> datetime:
    """Return the current UTC instant."""
    return datetime.now(UTC)


def get_clock() -> Clock:
    """Provide the clock used by request handling."""
    return system_clock


def get_db_connection(request: Request) -> Iterator[psycopg.Connection]:
    """Provide a synchronous psycopg 3 connection for one request.

    The connection's context manager commits on success and rolls back on
    error. Raises ``DatabaseNotConfiguredError`` (a ``RuntimeError``) when
    the app has no ``database_url``.
    """
    settings: Settings = request.app.state.settings
    if settings.database_url is None:
        raise DatabaseNotConfiguredError("Decks API database is not configured: Settings.database_url is None")

    import psycopg

    with psycopg.connect(settings.database_url) as connection:
        yield connection
