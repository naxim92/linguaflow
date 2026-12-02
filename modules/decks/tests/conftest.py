from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from openapi_schema_validator import OAS31Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012
from ruamel.yaml import YAML

if TYPE_CHECKING:
    import psycopg

REPO_ROOT = Path(__file__).resolve().parents[3]
OPENAPI_PATH = REPO_ROOT / "docs" / "modules" / "decks" / "openapi.yaml"


def _load_yaml_rejecting_duplicates(path: Path) -> object:
    yaml = YAML(typ="safe")
    yaml.allow_duplicate_keys = False
    with path.open(encoding="utf-8") as stream:
        return yaml.load(stream)


@pytest.fixture(scope="session")
def load_yaml() -> Callable[[Path], object]:
    """Loader used for the contract; duplicate mapping keys raise an error."""
    return _load_yaml_rejecting_duplicates


@pytest.fixture(scope="session")
def openapi_document() -> dict:
    document = _load_yaml_rejecting_duplicates(OPENAPI_PATH)
    assert isinstance(document, dict)
    return document


DOCUMENT_URI = "urn:linguaflow:decks:openapi"

SchemaValidatorFactory = Callable[[str], OAS31Validator]


@pytest.fixture(scope="session")
def schema_validator(openapi_document: dict) -> SchemaValidatorFactory:
    """Return a factory building OpenAPI 3.1 validators for document pointers.

    Accepts a component schema name (``"Card"``) or a JSON pointer into the
    document (``"#/paths/~1sessions/get/..."``). References inside the schema
    resolve against the complete OpenAPI document. Shared by the contract and
    HTTP API suites.
    """
    registry = Registry().with_resource(
        DOCUMENT_URI,
        Resource(contents=openapi_document, specification=DRAFT202012),
    )

    def factory(target: str) -> OAS31Validator:
        pointer = target if target.startswith("#") else f"#/components/schemas/{target}"
        return OAS31Validator({"$ref": f"{DOCUMENT_URI}{pointer}"}, registry=registry)

    return factory


# ---------------------------------------------------------------------------
# PostgreSQL test database (D-025, D-026)
#
# Opt-in: only tests that request `db_connection` (directly or through
# `decks_test_data` / `postgres_client`) touch PostgreSQL, and they are marked
# `postgres` automatically. Contract tests never import psycopg.
#
# The database is provisioned by compose.test.yaml (see README). Tests require
# DECKS_TEST_DATABASE_URL and refuse any database other than decks_api_test.
# ---------------------------------------------------------------------------

TEST_DATABASE_URL_ENV = "DECKS_TEST_DATABASE_URL"
TEST_DATABASE_NAME = "decks_api_test"
TEST_SEED_PATH = REPO_ROOT / "modules" / "decks" / "tests" / "fixtures" / "postgres" / "decks_test_seed.sql"

POSTGRES_FIXTURES = frozenset({"db_connection", "decks_test_data", "postgres_client"})


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if POSTGRES_FIXTURES.intersection(getattr(item, "fixturenames", ())):
            item.add_marker(pytest.mark.postgres)


@pytest.fixture(scope="session")
def test_database_url() -> str:
    """The explicit test DSN; fails closed unless it names decks_api_test.

    No fallback to libpq environment variables (PGDATABASE etc.) or a default
    DSN: an unset variable or a DSN without an explicit ``dbname`` fails.
    """
    psycopg = pytest.importorskip("psycopg", reason="Decks backend dependencies not installed")
    url = os.environ.get(TEST_DATABASE_URL_ENV, "").strip()
    if not url:
        pytest.fail(
            f"{TEST_DATABASE_URL_ENV} is not set; start the test database with "
            "`docker compose -f compose.test.yaml run --rm migrate` and export the "
            "test DSN (see README).",
            pytrace=False,
        )
    try:
        dbname = psycopg.conninfo.conninfo_to_dict(url).get("dbname")
    except psycopg.ProgrammingError as error:
        pytest.fail(f"{TEST_DATABASE_URL_ENV} is not a valid connection string: {error}", pytrace=False)
    if dbname != TEST_DATABASE_NAME:
        pytest.fail(
            f"Refusing to use database {dbname!r} from {TEST_DATABASE_URL_ENV}: "
            f"tests run only against {TEST_DATABASE_NAME!r}.",
            pytrace=False,
        )
    return url


@pytest.fixture
def db_connection(test_database_url: str) -> Iterator[psycopg.Connection]:
    """A connection holding one transaction for the whole test; always rolled back.

    The transaction is opened with ``force_rollback=True``, so nothing a test
    or the app does through this connection is ever committed. Inside it,
    ``connection.transaction()`` creates savepoints and an explicit
    ``connection.commit()`` raises ``ProgrammingError``. Fixtures that depend
    on this one (such as ``postgres_client``) are torn down first, so the
    rollback happens after the client has closed.
    """
    import psycopg

    connection = psycopg.connect(test_database_url, autocommit=True)
    try:
        current = connection.execute("SELECT current_database()").fetchone()[0]
        if current != TEST_DATABASE_NAME:
            pytest.fail(
                f"Connected to database {current!r}, expected {TEST_DATABASE_NAME!r}; refusing to continue.",
                pytrace=False,
            )
        with connection.transaction(force_rollback=True):
            yield connection
    finally:
        connection.close()


@dataclass(frozen=True)
class DecksTestData:
    """Identifiers and values loaded from modules/decks/tests/fixtures/postgres/decks_test_seed.sql.

    Matches the default test context headers: learning language ``ru``,
    interface locale ``en-US``, CEFR ``B1``.
    """

    learning_language: str = "ru"
    interface_locale: str = "en-US"
    cefr_level: str = "B1"
    daily_word_limit: int = 3
    near_threshold_percent: Decimal = Decimal("20.00")
    policy_version: str = "test-policy-v1"
    tags: dict[str, str] = field(
        default_factory=lambda: {
            "home": "00000000-0000-4000-a000-000000000101",
            "travel": "00000000-0000-4000-a000-000000000102",
        }
    )
    parts_of_speech: tuple[str, ...] = ("noun", "verb")
    eligible_item_ids: dict[str, str] = field(
        default_factory=lambda: {
            "дом": "00000000-0000-4000-a000-000000000201",
            "поезд": "00000000-0000-4000-a000-000000000202",
            "читать": "00000000-0000-4000-a000-000000000203",
            "ехать": "00000000-0000-4000-a000-000000000204",
        }
    )
    other_level_item_id: str = "00000000-0000-4000-a000-000000000205"
    inactive_item_id: str = "00000000-0000-4000-a000-000000000206"
    other_language_item_id: str = "00000000-0000-4000-a000-000000000207"
    accepted_answers: dict[str, tuple[str, ...]] = field(
        default_factory=lambda: {
            "дом": ("house", "home"),
            "поезд": ("train",),
            "читать": ("to read", "read"),
            "ехать": ("to go", "to ride"),
        }
    )


@pytest.fixture
def decks_test_data(db_connection: psycopg.Connection) -> DecksTestData:
    """Load the controlled test dataset into the test's transaction."""
    db_connection.execute(TEST_SEED_PATH.read_text(encoding="utf-8"))
    return DecksTestData()
