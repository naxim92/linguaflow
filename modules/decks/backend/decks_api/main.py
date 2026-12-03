"""ASGI entry point: ``uvicorn decks_api.main:app``.

Settings come only from the environment (``decks_api.settings``); invalid
values stop the process at import time. JSON logging is configured here,
before the app is built, so every record (including Uvicorn's) is a JSON line
on stdout. Without ``DECKS_DATABASE_URL`` the app still starts: liveness is
``200`` and readiness stays ``503``.
"""

from __future__ import annotations

import logging

from decks_api.app import create_app
from decks_api.logging_config import configure_logging
from decks_api.settings import Settings

settings = Settings.from_env()
configure_logging(settings.log_level)
app = create_app(settings)

_logger = logging.getLogger("decks_api")
_logger.info("decks api configured: database %s, dev context %s",
             "configured" if settings.database_url else "not configured",
             "enabled" if settings.dev_context else "disabled")
