#!/usr/bin/env python3
"""Load the Decks local development seed into an already migrated database.

Usage::

    export DECKS_DEV_DATABASE_URL=postgresql://decks_app:<password>@127.0.0.1:5432/<dev-db>
    python modules/decks/db/local-seed/load_local_seed.py
    # or: python modules/decks/db/local-seed/load_local_seed.py --database-url <dsn>

Applies ``decks_local_seed.sql`` (next to this file) in a single transaction:
the ``decks.decks_settings`` row plus the A1 "en"/"tr" dictionaries with
``ru-RU`` accepted answers and the "basic" tag. Re-running is safe: rows have
stable identifiers and are upserted, so no duplicates appear.

The connection must be given explicitly through ``--database-url`` or
``DECKS_DEV_DATABASE_URL``. There is no fallback to ``DECKS_TEST_DATABASE_URL``
or libpq environment variables (``PGDATABASE`` ...); the DSN must name a
database, and the test database (``decks_api_test``) and PostgreSQL system
databases are refused. Requires ``psycopg`` from
``modules/decks/backend/requirements.txt``.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

import psycopg
from psycopg.conninfo import conninfo_to_dict

SEED_PATH = Path(__file__).resolve().parent / "decks_local_seed.sql"

DEV_DATABASE_URL_ENV = "DECKS_DEV_DATABASE_URL"
TEST_DATABASE_URL_ENV = "DECKS_TEST_DATABASE_URL"
REFUSED_DATABASES = frozenset({"decks_api_test", "postgres", "template0", "template1"})

USAGE_HINT = (
    f"Pass the development database explicitly: --database-url <dsn> or "
    f"{DEV_DATABASE_URL_ENV}=postgresql://decks_app:<password>@<host>:<port>/<dev-db>. "
    "The database must already be bootstrapped and migrated with Liquibase."
)


class SeedConfigError(Exception):
    """The connection is missing or unsafe; nothing was connected to."""


def resolve_database_url(cli_url: str | None, environ: Mapping[str, str]) -> str:
    """Return the explicit development DSN or raise ``SeedConfigError``."""
    source = "--database-url" if cli_url is not None else DEV_DATABASE_URL_ENV
    url = (cli_url if cli_url is not None else environ.get(DEV_DATABASE_URL_ENV, "")).strip()
    if not url:
        raise SeedConfigError(f"No development database configured. {USAGE_HINT}")
    try:
        dbname = conninfo_to_dict(url).get("dbname")
    except psycopg.ProgrammingError as error:
        raise SeedConfigError(f"{source} is not a valid connection string: {error}") from None
    if not dbname:
        raise SeedConfigError(f"{source} must name the database explicitly (no libpq defaults). {USAGE_HINT}")
    if dbname in REFUSED_DATABASES:
        raise SeedConfigError(
            f"Refusing to seed database {dbname!r}: the local seed is only for a development database. {USAGE_HINT}"
        )
    test_url = environ.get(TEST_DATABASE_URL_ENV, "").strip()
    if test_url and test_url == url:
        raise SeedConfigError(f"{source} equals {TEST_DATABASE_URL_ENV}; refusing to seed the test database.")
    return url


def apply_seed(connection: psycopg.Connection) -> None:
    """Execute the seed in one transaction (a savepoint if one is already open)."""
    sql = SEED_PATH.read_text(encoding="utf-8")
    with connection.transaction():
        connection.execute(sql)


def summarize(connection: psycopg.Connection) -> list[tuple[str, str, int]]:
    return connection.execute(
        """
        SELECT i.learning_language, i.part_of_speech, count(*)::int
        FROM decks.vocabulary_item i
        JOIN decks.vocabulary_item_tag it ON it.vocabulary_item_id = i.id
        JOIN decks.vocabulary_tag t ON t.id = it.tag_id AND t.tag_key = 'basic'
        WHERE i.is_active AND i.cefr_level = 'A1' AND i.learning_language IN ('en', 'tr')
        GROUP BY 1, 2
        ORDER BY 1, 2
        """
    ).fetchall()


def main(argv: Sequence[str] | None = None, environ: Mapping[str, str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Load the Decks local development seed (settings + dictionaries).")
    parser.add_argument(
        "--database-url",
        help=f"libpq DSN of the development database (default: ${DEV_DATABASE_URL_ENV}).",
    )
    args = parser.parse_args(argv)
    environ = os.environ if environ is None else environ

    try:
        url = resolve_database_url(args.database_url, environ)
    except SeedConfigError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    try:
        with psycopg.connect(url, autocommit=True) as connection:
            database = connection.execute("SELECT current_database()").fetchone()[0]
            if database in REFUSED_DATABASES:
                print(f"error: connected to {database!r}; refusing to seed it.", file=sys.stderr)
                return 2
            apply_seed(connection)
            summary = summarize(connection)
    except psycopg.Error as error:
        print(f"error: seed not loaded, transaction rolled back: {error}", file=sys.stderr)
        return 1

    print(f"Decks local seed loaded into {database!r}:")
    for language, part_of_speech, count in summary:
        print(f"  {language} A1 {part_of_speech}: {count}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
