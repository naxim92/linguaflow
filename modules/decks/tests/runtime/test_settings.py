"""Runtime settings loaded from the environment (backend-launch-handoff.md, work 1, 2, 5).

``Settings.from_env`` reads ``DECKS_DATABASE_URL``, ``DECKS_LOG_LEVEL`` and the
explicitly enabled dev-only learner context (``DECKS_DEV_CONTEXT`` plus the
``DECKS_DEV_*`` defaults). No PostgreSQL is needed.
"""

from __future__ import annotations

import pytest

decks_api = pytest.importorskip("decks_api", reason="Decks backend dependencies not installed")

from decks_api.settings import DevContext, Settings, SettingsError  # noqa: E402

DSN = "postgresql://decks_app:s3cret-password@db:5432/decks_api_dev"


def test_defaults_without_environment() -> None:
    settings = Settings.from_env({})

    assert settings.database_url is None
    assert settings.log_level == "INFO"
    assert settings.dev_context is None


def test_plain_settings_constructor_keeps_previous_defaults() -> None:
    """Tests and embedders still build ``Settings()`` with no database and no dev mode."""
    settings = Settings()

    assert settings.database_url is None
    assert settings.dev_context is None


def test_database_url_and_log_level_from_environment() -> None:
    settings = Settings.from_env({"DECKS_DATABASE_URL": DSN, "DECKS_LOG_LEVEL": "debug"})

    assert settings.database_url == DSN
    assert settings.log_level == "DEBUG"


def test_blank_database_url_means_not_configured() -> None:
    assert Settings.from_env({"DECKS_DATABASE_URL": "   "}).database_url is None


def test_database_url_is_not_in_repr() -> None:
    settings = Settings.from_env({"DECKS_DATABASE_URL": DSN})

    assert "s3cret-password" not in repr(settings)
    assert DSN not in repr(settings)


def test_invalid_log_level_is_rejected() -> None:
    with pytest.raises(SettingsError, match="DECKS_LOG_LEVEL"):
        Settings.from_env({"DECKS_LOG_LEVEL": "LOUD"})


@pytest.mark.parametrize("value", ["", "false", "0", "no", "off", "False"])
def test_dev_context_disabled_unless_explicitly_enabled(value: str) -> None:
    environ = {"DECKS_DEV_CONTEXT": value, "DECKS_DEV_USER_ID": "someone"}

    assert Settings.from_env(environ).dev_context is None


@pytest.mark.parametrize("value", ["true", "1", "yes", "on", "TRUE"])
def test_dev_context_defaults_when_enabled(value: str) -> None:
    settings = Settings.from_env({"DECKS_DEV_CONTEXT": value})

    assert settings.dev_context == DevContext(
        user_id="local-dev-user",
        learning_language="en",
        interface_locale="ru-RU",
        cefr_level="A1",
        timezone="Europe/Moscow",
    )


def test_dev_context_values_from_environment() -> None:
    settings = Settings.from_env(
        {
            "DECKS_DEV_CONTEXT": "true",
            "DECKS_DEV_USER_ID": "dev-2",
            "DECKS_DEV_LEARNING_LANGUAGE": "tr",
            "DECKS_DEV_INTERFACE_LOCALE": "en-US",
            "DECKS_DEV_CEFR_LEVEL": "B1",
            "DECKS_DEV_TIMEZONE": "Europe/Moscow",
        }
    )

    assert settings.dev_context == DevContext("dev-2", "tr", "en-US", "B1", "Europe/Moscow")


def test_unrecognised_dev_context_flag_is_rejected() -> None:
    with pytest.raises(SettingsError, match="DECKS_DEV_CONTEXT"):
        Settings.from_env({"DECKS_DEV_CONTEXT": "maybe"})


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("DECKS_DEV_USER_ID", "x" * 201),
        ("DECKS_DEV_LEARNING_LANGUAGE", "e"),
        ("DECKS_DEV_INTERFACE_LOCALE", "ru_RU!"),
        ("DECKS_DEV_CEFR_LEVEL", "D1"),
        ("DECKS_DEV_TIMEZONE", "Mars/Olympus"),
    ],
)
def test_invalid_dev_context_values_fail_at_startup(name: str, value: str) -> None:
    with pytest.raises(SettingsError, match=name):
        Settings.from_env({"DECKS_DEV_CONTEXT": "true", name: value})


# --- Browser CORS allowlist (frontend deployment wiring) ---------------------


def test_cors_allowlist_is_empty_by_default() -> None:
    assert Settings.from_env({}).cors_allowed_origins == ()
    assert Settings().cors_allowed_origins == ()


def test_cors_allowlist_from_comma_separated_origins() -> None:
    settings = Settings.from_env(
        {"DECKS_CORS_ALLOWED_ORIGINS": " http://localhost:8080, http://127.0.0.1:8080 ,,"}
    )

    assert settings.cors_allowed_origins == ("http://localhost:8080", "http://127.0.0.1:8080")


def test_cors_allowlist_drops_trailing_slash_and_duplicates() -> None:
    settings = Settings.from_env(
        {"DECKS_CORS_ALLOWED_ORIGINS": "https://decks.example/,https://decks.example"}
    )

    assert settings.cors_allowed_origins == ("https://decks.example",)


@pytest.mark.parametrize(
    "value",
    [
        "*",
        "localhost:8080",
        "ftp://localhost",
        "http://localhost:8080/app",
        "http://localhost:8080?x=1",
        "http://user@localhost:8080",
        "http://",
    ],
)
def test_invalid_cors_origins_fail_at_startup(value: str) -> None:
    with pytest.raises(SettingsError, match="DECKS_CORS_ALLOWED_ORIGINS"):
        Settings.from_env({"DECKS_CORS_ALLOWED_ORIGINS": value})
