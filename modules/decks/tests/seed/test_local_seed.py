"""Tests for the local development seed and its loader (local-seed-handoff.md).

The loader lives in ``modules/decks/db/local-seed/load_local_seed.py`` and is
loaded here by path (it is a standalone script, not part of ``decks_api``).

- DSN safety checks run without PostgreSQL.
- Seed content and idempotency run against the disposable test database
  through ``db_connection``: the loader's ``apply_seed`` works inside the
  per-test transaction (as a savepoint), which is always rolled back, so the
  test database never keeps local seed data.
"""

from __future__ import annotations

import importlib.util
from decimal import Decimal
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    import psycopg

pytest.importorskip("psycopg", reason="Decks backend dependencies not installed")

REPO_ROOT = Path(__file__).resolve().parents[4]
SEED_DIR = REPO_ROOT / "modules" / "decks" / "db" / "local-seed"
LOADER_PATH = SEED_DIR / "load_local_seed.py"

EXPECTED_LEMMAS: dict[tuple[str, str], set[str]] = {
    ("en", "verb"): {"be", "have", "do", "go", "come"},
    ("en", "noun"): {"person", "day", "water", "house", "book"},
    ("tr", "verb"): {"olmak", "yapmak", "gitmek", "gelmek", "yemek"},
    ("tr", "noun"): {"kişi", "gün", "su", "ev", "kitap"},
}


@pytest.fixture(scope="module")
def loader() -> ModuleType:
    spec = importlib.util.spec_from_file_location("load_local_seed", LOADER_PATH)
    assert spec is not None and spec.loader is not None, f"loader not found at {LOADER_PATH}"
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------------------
# Separation from schema migrations and the pytest fixture (acceptance 1)
# ---------------------------------------------------------------------------


def test_seed_is_separate_from_changelog_and_test_fixture(loader: ModuleType) -> None:
    seed_path = Path(loader.SEED_PATH).resolve()
    assert seed_path.is_file()
    assert seed_path.parent == SEED_DIR.resolve()
    changelog_dir = REPO_ROOT / "modules" / "decks" / "db" / "liquibase"
    for changelog_file in changelog_dir.rglob("*"):
        if changelog_file.is_file():
            assert "local-seed" not in changelog_file.read_text(encoding="utf-8")
    assert seed_path != (
        REPO_ROOT / "modules" / "decks" / "tests" / "fixtures" / "postgres" / "decks_test_seed.sql"
    ).resolve()


def test_seed_file_contains_no_credentials(loader: ModuleType) -> None:
    text = Path(loader.SEED_PATH).read_text(encoding="utf-8").lower()
    assert "password" not in text
    assert "postgresql://" not in text


# ---------------------------------------------------------------------------
# DSN safety (acceptance 5) — no PostgreSQL needed
# ---------------------------------------------------------------------------


def _forbid_connect(monkeypatch: pytest.MonkeyPatch, loader: ModuleType) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        raise AssertionError("loader must not connect without a valid explicit DSN")

    monkeypatch.setattr(loader.psycopg, "connect", fail)


def test_missing_dsn_refuses_with_instructions(
    loader: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _forbid_connect(monkeypatch, loader)
    environ = {
        # A test DSN and libpq variables must never be used as a fallback.
        "DECKS_TEST_DATABASE_URL": "postgresql://u@127.0.0.1:55432/decks_api_test",
        "PGDATABASE": "postgres",
        "PGHOST": "127.0.0.1",
    }
    assert loader.main([], environ=environ) == 2
    err = capsys.readouterr().err
    assert "DECKS_DEV_DATABASE_URL" in err
    assert "--database-url" in err


def test_blank_dsn_refuses(loader: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    _forbid_connect(monkeypatch, loader)
    assert loader.main([], environ={"DECKS_DEV_DATABASE_URL": "   "}) == 2


@pytest.mark.parametrize(
    "dsn",
    [
        "postgresql://decks_app@127.0.0.1:5432",  # no explicit database
        "postgresql://decks_app@127.0.0.1:55432/decks_api_test",  # the test database
        "postgresql://decks_app@127.0.0.1:5432/postgres",  # system databases
        "postgresql://decks_app@127.0.0.1:5432/template1",
        "not a dsn ===",
    ],
)
def test_unsafe_dsn_refuses(loader: ModuleType, monkeypatch: pytest.MonkeyPatch, dsn: str) -> None:
    _forbid_connect(monkeypatch, loader)
    assert loader.main(["--database-url", dsn], environ={}) == 2
    assert loader.main([], environ={"DECKS_DEV_DATABASE_URL": dsn}) == 2


def test_dsn_equal_to_test_dsn_refuses(loader: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    _forbid_connect(monkeypatch, loader)
    dsn = "postgresql://decks_app@127.0.0.1:5432/decks_local"
    environ = {"DECKS_DEV_DATABASE_URL": dsn, "DECKS_TEST_DATABASE_URL": dsn}
    assert loader.main([], environ=environ) == 2


def test_explicit_dev_dsn_is_accepted(loader: ModuleType) -> None:
    dsn = "postgresql://decks_app@127.0.0.1:5432/decks_local"
    assert loader.resolve_database_url(None, {"DECKS_DEV_DATABASE_URL": dsn}) == dsn
    other = "postgresql://decks_app@127.0.0.1:5432/decks_other"
    # The command-line argument takes precedence over the environment.
    assert loader.resolve_database_url(other, {"DECKS_DEV_DATABASE_URL": dsn}) == other


# ---------------------------------------------------------------------------
# Content, settings and idempotency (acceptance 2–4) — test database
# ---------------------------------------------------------------------------


def _snapshot(connection: psycopg.Connection) -> dict[str, list[tuple]]:
    queries = {
        "settings": "SELECT * FROM decks.decks_settings ORDER BY id",
        "tags": "SELECT id, learning_language, tag_key, display_name FROM decks.vocabulary_tag ORDER BY id",
        "items": (
            "SELECT id, learning_language, cefr_level, lemma, part_of_speech, is_active, updated_at "
            "FROM decks.vocabulary_item ORDER BY id"
        ),
        "item_tags": "SELECT * FROM decks.vocabulary_item_tag ORDER BY 1, 2",
        "answers": (
            "SELECT id, vocabulary_item_id, interface_locale, answer_text FROM decks.accepted_answer ORDER BY id"
        ),
    }
    return {name: connection.execute(sql).fetchall() for name, sql in queries.items()}


def test_seed_loads_dictionaries(loader: ModuleType, db_connection: psycopg.Connection) -> None:
    loader.apply_seed(db_connection)

    rows = db_connection.execute(
        """
        SELECT i.learning_language, i.part_of_speech, i.lemma, i.cefr_level, i.is_active
        FROM decks.vocabulary_item i
        """
    ).fetchall()
    by_group: dict[tuple[str, str], list[str]] = {}
    for language, pos, lemma, level, active in rows:
        assert level == "A1"
        assert active is True
        by_group.setdefault((language, pos), []).append(lemma)
    assert {key: sorted(v) for key, v in by_group.items()} == {
        key: sorted(v) for key, v in EXPECTED_LEMMAS.items()
    }

    # Every item has a non-empty ru-RU answer and is tagged "basic" of its own language.
    missing = db_connection.execute(
        """
        SELECT i.lemma FROM decks.vocabulary_item i
        WHERE NOT EXISTS (
            SELECT 1 FROM decks.accepted_answer a
            WHERE a.vocabulary_item_id = i.id AND a.interface_locale = 'ru-RU' AND btrim(a.answer_text) <> ''
        )
        OR NOT EXISTS (
            SELECT 1 FROM decks.vocabulary_item_tag it
            JOIN decks.vocabulary_tag t ON t.id = it.tag_id
            WHERE it.vocabulary_item_id = i.id AND t.tag_key = 'basic'
              AND t.learning_language = i.learning_language
        )
        """
    ).fetchall()
    assert missing == []

    locales = {row[0] for row in db_connection.execute("SELECT DISTINCT interface_locale FROM decks.accepted_answer")}
    assert locales == {"ru-RU"}
    tags = db_connection.execute(
        "SELECT learning_language, tag_key FROM decks.vocabulary_tag ORDER BY 1"
    ).fetchall()
    assert tags == [("en", "basic"), ("tr", "basic")]
    assert db_connection.execute("SELECT count(*) FROM decks.vocabulary_item_tag").fetchone()[0] == 20


def test_seed_loads_settings(loader: ModuleType, db_connection: psycopg.Connection) -> None:
    loader.apply_seed(db_connection)
    rows = db_connection.execute(
        """
        SELECT id, daily_word_limit, near_threshold_percent, mastery_weight, difficulty_weight,
               recency_weight, exploration_probability, policy_version
        FROM decks.decks_settings
        """
    ).fetchall()
    assert len(rows) == 1
    (row,) = rows
    assert row[:7] == (
        1,
        10,
        Decimal("20.00"),
        Decimal("0.7000"),
        Decimal("0.3000"),
        Decimal("0.0000"),
        Decimal("0.0000"),
    )
    assert row[7].strip() != ""
    assert row[7].startswith("local-seed-")
    # Same predicate as GET /health/ready.
    assert db_connection.execute("SELECT 1 FROM decks.decks_settings WHERE id = 1").fetchone() is not None


def test_reloading_is_idempotent(loader: ModuleType, db_connection: psycopg.Connection) -> None:
    loader.apply_seed(db_connection)
    first = _snapshot(db_connection)
    loader.apply_seed(db_connection)
    loader.apply_seed(db_connection)
    assert _snapshot(db_connection) == first
    assert len(first["items"]) == 20
    assert len(first["tags"]) == 2


def test_reloading_restores_drifted_seed_rows(loader: ModuleType, db_connection: psycopg.Connection) -> None:
    loader.apply_seed(db_connection)
    db_connection.execute("UPDATE decks.decks_settings SET daily_word_limit = 3, policy_version = 'manual'")
    db_connection.execute("UPDATE decks.vocabulary_item SET is_active = false, cefr_level = 'B2'")
    db_connection.execute("UPDATE decks.vocabulary_tag SET display_name = 'changed'")
    db_connection.execute("UPDATE decks.accepted_answer SET answer_text = 'x'")
    loader.apply_seed(db_connection)
    assert db_connection.execute("SELECT daily_word_limit FROM decks.decks_settings").fetchone()[0] == 10
    assert db_connection.execute(
        "SELECT count(*) FROM decks.vocabulary_item WHERE is_active AND cefr_level = 'A1'"
    ).fetchone()[0] == 20
    assert db_connection.execute(
        "SELECT count(*) FROM decks.accepted_answer WHERE answer_text = 'x'"
    ).fetchone()[0] == 0
    assert db_connection.execute(
        "SELECT count(*) FROM decks.vocabulary_tag WHERE display_name = 'changed'"
    ).fetchone()[0] == 0


def test_seed_reuses_existing_basic_tag(loader: ModuleType, db_connection: psycopg.Connection) -> None:
    """A pre-existing (language, "basic") tag with another id is reused, not duplicated."""
    existing = "11111111-1111-4111-8111-111111111111"
    db_connection.execute(
        "INSERT INTO decks.vocabulary_tag (id, learning_language, tag_key, display_name) "
        "VALUES (%s, 'en', 'basic', 'Basic')",
        (existing,),
    )
    loader.apply_seed(db_connection)
    loader.apply_seed(db_connection)
    tags = db_connection.execute(
        "SELECT id::text FROM decks.vocabulary_tag WHERE learning_language = 'en' AND tag_key = 'basic'"
    ).fetchall()
    assert tags == [(existing,)]
    assert db_connection.execute(
        "SELECT count(*) FROM decks.vocabulary_item_tag WHERE tag_id = %s", (existing,)
    ).fetchone()[0] == 10


def test_failed_load_leaves_no_partial_data(
    loader: ModuleType, db_connection: psycopg.Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The seed is applied in one transaction: an error rolls back everything."""
    import psycopg as _psycopg

    broken = tmp_path / "broken.sql"
    broken.write_text(
        Path(loader.SEED_PATH).read_text(encoding="utf-8") + "\nSELECT * FROM decks.no_such_table;\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(loader, "SEED_PATH", broken)
    with pytest.raises(_psycopg.errors.UndefinedTable):
        loader.apply_seed(db_connection)
    assert db_connection.execute("SELECT count(*) FROM decks.vocabulary_item").fetchone()[0] == 0
    assert db_connection.execute("SELECT count(*) FROM decks.decks_settings").fetchone()[0] == 0
