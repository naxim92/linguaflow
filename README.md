# linguaflow

The shared planning and implementation workflow for functional modules is documented in [docs/ai-workflow/README.md](docs/ai-workflow/README.md). Start a module-planning chat with [docs/ai-workflow/new-chat-prompt.md](docs/ai-workflow/new-chat-prompt.md).

Decks API design artifacts:

- [API design and implementation notes](docs/modules/decks/api.md)
- [OpenAPI 3.1 contract](docs/modules/decks/openapi.yaml)
- [API test plan](docs/modules/decks/api-test-plan.md)
- [Proposed database schema](docs/modules/decks/database-schema.md)
- [Liquibase migrations](modules/decks/db/liquibase/README.md)

## Running tests

The repository has the Decks FastAPI backend (`modules/decks/backend/decks_api`)
implementing every operation of the OpenAPI contract. The runnable contract suite
checks the Decks OpenAPI contract statically: duplicate YAML keys, OpenAPI 3.1
validity, every declared route/method/operation ID, parameters, response
statuses and media types, shared Problem Details error responses, and
representative valid/invalid payloads for each schema (session filters, answer
and rating validation, next-card variants, nullable progress rates). Install the test dependencies in a virtual
environment, then run pytest:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-test.txt
python -m pytest
```

Run only contract checks with:

```sh
python -m pytest -m contract
```

The pytest configuration reserves `unit`, `api`, and `postgres` markers for the
domain, HTTP, and database tests described in the [test plan](docs/modules/decks/api-test-plan.md).
HTTP acceptance tests for the scenarios in the test plan were written test-first
(D-023) and pass against the implemented endpoints. Unit tests in `tests/unit`
cover the domain policies (answer evaluation, review priority, period
boundaries) without HTTP or PostgreSQL. Every API response is checked
against the OpenAPI contract (declared status, media type, body schema). The
`decks` fixture drives the API over `postgres_client` with the controlled seed
loaded; the app clock is replaced by a controllable `test_clock` (default
2026-12-01T09:00Z), and `unreachable_database` simulates a persistence outage
for the `503` scenarios.

HTTP API tests live in `tests/api` and are marked `api` automatically. They
call the FastAPI app from `modules/decks/backend/decks_api` in-process through
Starlette `TestClient` and need the backend dependencies in addition to the
contract tooling. The backend requirements install `httpx2` (not legacy
`httpx`), which Starlette 1.2+ `TestClient` uses without a deprecation warning:

```sh
python -m pip install -r requirements-test.txt -r modules/decks/backend/requirements.txt
python -m pytest -m api
```

Without the backend dependencies, API tests are skipped and the contract suite
still runs.

### PostgreSQL test database

API/PostgreSQL tests use a disposable PostgreSQL 17 database defined in
[`compose.test.yaml`](compose.test.yaml), separate from any development setup.
Liquibase 4.31.1 applies the existing
[bootstrap and schema changelogs](modules/decks/db/liquibase/README.md). Data
lives on tmpfs, PostgreSQL is published only on `127.0.0.1:55432` (override
with `DECKS_TEST_DB_PORT`), and all credentials in the file are test-only.

```sh
# Set up: start PostgreSQL, run bootstrap, then schema migrations.
docker compose -f compose.test.yaml run --rm migrate

# Point the tests at it (runtime role decks_app, as the backend uses).
export DECKS_TEST_DATABASE_URL=postgresql://decks_app:decks_app_test_password@127.0.0.1:55432/decks_api_test

# Tear down: removes the container and all data.
docker compose -f compose.test.yaml down --remove-orphans
```

Tests that use the `db_connection`, `decks_test_data`, or `postgres_client`
fixtures are marked `postgres` automatically. They fail (never fall back to
another database) when `DECKS_TEST_DATABASE_URL` is unset or names any
database other than `decks_api_test`. Each test runs in one transaction that is
always rolled back after its client closes; `postgres_client` shares that
transaction with the app through the `get_db_connection` override. Controlled
test settings, vocabulary, and accepted answers are loaded by `decks_test_data`
from [`tests/fixtures/postgres/decks_test_seed.sql`](tests/fixtures/postgres/decks_test_seed.sql),
separately from production content and schema migrations.

### Health probes

The app exposes operational probes at its root, outside the versioned Decks
contract and without context headers: `GET /health/live` returns `200`
whenever the process serves HTTP (it never touches the database);
`GET /health/ready` returns `200` only when the database is reachable and the
`decks.decks_settings` row is loaded, otherwise `503` Problem Details
(`DEPENDENCY_UNAVAILABLE` or `NOT_READY`).

Choosing a suite:

```sh
python -m pytest -m contract           # contract only: no backend deps, no PostgreSQL
python -m pytest -m "not postgres"     # everything that does not need PostgreSQL
python -m pytest -m api                # API tests; PostgreSQL-backed ones need the DSN above
python -m pytest -m postgres           # PostgreSQL-backed tests only
python -m pytest -m unit               # domain policy unit tests (backend deps, no PostgreSQL)
```
