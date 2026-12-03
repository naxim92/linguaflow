"""Application settings, loaded from the environment for the ASGI entry point.

Environment variables (all optional):

- ``DECKS_DATABASE_URL`` — libpq connection string of the runtime role
  (``decks_app``). Unset or blank: no database is configured; the app still
  starts (liveness ``200``) but readiness and Decks operations return ``503``.
- ``DECKS_LOG_LEVEL`` — ``DEBUG``, ``INFO`` (default), ``WARNING``, ``ERROR``
  or ``CRITICAL``.
- ``DECKS_DEV_CONTEXT`` — ``true`` enables the dev-only learner context
  adapter (see ``decks_api.context``). Disabled unless explicitly enabled.
  Its values come from ``DECKS_DEV_USER_ID`` (default ``local-dev-user``),
  ``DECKS_DEV_LEARNING_LANGUAGE`` (``en``), ``DECKS_DEV_INTERFACE_LOCALE``
  (``ru-RU``), ``DECKS_DEV_CEFR_LEVEL`` (``A1``) and ``DECKS_DEV_TIMEZONE``
  (``Europe/Moscow``), validated like the corresponding request headers.

Invalid values raise ``SettingsError`` so the process fails at startup.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import urlsplit

LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")

_TRUE = frozenset({"1", "true", "yes", "on"})
_FALSE = frozenset({"", "0", "false", "no", "off"})


class SettingsError(ValueError):
    """An environment variable holds an invalid value."""


@dataclass(frozen=True)
class DevContext:
    """Fixed learner context used by the dev-only context adapter.

    The local date is not configured: it is derived per request from the
    effective timezone and the app clock.
    """

    user_id: str = "local-dev-user"
    learning_language: str = "en"
    interface_locale: str = "ru-RU"
    cefr_level: str = "A1"
    timezone: str = "Europe/Moscow"


_DEV_ENV = {
    "user_id": ("DECKS_DEV_USER_ID", "X-User-Id"),
    "learning_language": ("DECKS_DEV_LEARNING_LANGUAGE", "X-Learning-Language"),
    "interface_locale": ("DECKS_DEV_INTERFACE_LOCALE", "X-Interface-Locale"),
    "cefr_level": ("DECKS_DEV_CEFR_LEVEL", "X-CEFR-Level"),
    "timezone": ("DECKS_DEV_TIMEZONE", "X-Device-Timezone"),
}


@dataclass(frozen=True)
class Settings:
    """Application settings passed to ``create_app``.

    ``database_url`` is a libpq connection string used by the default
    connection provider; ``None`` means no database is configured. It is kept
    out of ``repr`` so it never reaches logs. ``dev_context`` is ``None``
    unless the dev-only learner context is explicitly enabled.
    """

    database_url: str | None = field(default=None, repr=False)
    log_level: str = "INFO"
    dev_context: DevContext | None = None
    cors_allowed_origins: tuple[str, ...] = ()

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> Settings:
        environ = os.environ if environ is None else environ

        database_url = environ.get("DECKS_DATABASE_URL", "").strip() or None

        log_level = environ.get("DECKS_LOG_LEVEL", "INFO").strip().upper() or "INFO"
        if log_level not in LOG_LEVELS:
            raise SettingsError(f"DECKS_LOG_LEVEL must be one of {', '.join(LOG_LEVELS)}.")

        flag = environ.get("DECKS_DEV_CONTEXT", "").strip().lower()
        if flag not in _TRUE | _FALSE:
            raise SettingsError("DECKS_DEV_CONTEXT must be true or false.")
        dev_context = _dev_context(environ) if flag in _TRUE else None

        cors_allowed_origins = _cors_origins(environ.get("DECKS_CORS_ALLOWED_ORIGINS", ""))

        return cls(
            database_url=database_url,
            log_level=log_level,
            dev_context=dev_context,
            cors_allowed_origins=cors_allowed_origins,
        )


def _cors_origins(value: str) -> tuple[str, ...]:
    """Parse the explicit CORS allowlist; every entry must be a bare http(s) origin."""
    origins: list[str] = []
    for raw in value.split(","):
        entry = raw.strip()
        if not entry:
            continue
        origin = entry[:-1] if entry.endswith("/") else entry
        try:
            parts = urlsplit(origin)
            parts.port  # noqa: B018 - raises ValueError for an invalid port
        except ValueError:
            parts = None
        if (
            parts is None
            or parts.scheme not in ("http", "https")
            or not parts.hostname
            or parts.username is not None
            or parts.path
            or parts.query
            or parts.fragment
            or origin != f"{parts.scheme}://{parts.netloc}"
        ):
            raise SettingsError(
                "DECKS_CORS_ALLOWED_ORIGINS must list origins like http://localhost:8080 "
                f"(scheme://host[:port], no path or wildcard); got {entry!r}."
            )
        if origin not in origins:
            origins.append(origin)
    return tuple(origins)


def _dev_context(environ: Mapping[str, str]) -> DevContext:
    from decks_api.context import validate_context_values

    defaults = DevContext()
    values = {
        name: environ.get(variable, "").strip() or getattr(defaults, name)
        for name, (variable, _) in _DEV_ENV.items()
    }
    errors = validate_context_values(
        user_id=values["user_id"],
        learning_language=values["learning_language"],
        interface_locale=values["interface_locale"],
        cefr_level=values["cefr_level"],
        timezone=values["timezone"],
    )
    if errors:
        header_to_env = {header: variable for variable, header in _DEV_ENV.values()}
        problems = "; ".join(f"{header_to_env.get(e.field, e.field)}: {e.message}" for e in errors)
        raise SettingsError(f"Invalid dev context settings: {problems}")
    return DevContext(**values)
