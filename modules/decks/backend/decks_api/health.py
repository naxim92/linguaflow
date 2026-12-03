"""Operational health probes, outside the versioned Decks client contract.

- ``GET /health/live``: the process serves HTTP. Touches no dependency, so a
  database outage never makes the service look dead (no restart loops).
- ``GET /health/ready``: the service can handle Decks operations: the
  database is reachable through the normal connection provider and the
  module settings row (``decks.decks_settings``) is loaded. Otherwise ``503``
  Problem Details: ``DEPENDENCY_UNAVAILABLE`` when the database cannot be
  reached or is not configured, ``NOT_READY`` when the schema is not
  migrated, the runtime role lacks grants, or settings are missing.

Neither probe requires learner context headers.
"""

from __future__ import annotations

from typing import Annotated, Any

import psycopg
from fastapi import APIRouter, Depends

from decks_api.dependencies import get_db_connection
from decks_api.problems import DecksError

router = APIRouter(prefix="/health", tags=["health"], include_in_schema=False)


@router.get("/live")
def live() -> dict[str, Any]:
    return {"status": "ok"}


@router.get("/ready")
def ready(connection: Annotated[psycopg.Connection, Depends(get_db_connection)]) -> dict[str, Any]:
    try:
        with connection.transaction():
            settings = connection.execute("SELECT 1 FROM decks.decks_settings WHERE id = 1").fetchone()
    except (psycopg.errors.UndefinedTable, psycopg.errors.InvalidSchemaName, psycopg.errors.InsufficientPrivilege):
        # Schema not migrated yet, or the runtime role lacks its grants.
        raise DecksError(503, "NOT_READY", "Decks database schema is not available.") from None
    if settings is None:
        raise DecksError(503, "NOT_READY", "Decks module settings are not loaded.")
    return {"status": "ready", "checks": {"database": "ok", "settings": "ok"}}
