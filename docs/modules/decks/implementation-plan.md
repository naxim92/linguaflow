# Decks — test implementation plan

**Status:** `IN REVIEW`

## Handoff scope

Implement the test suite before implementing Decks application behavior. This handoff covers test tooling and executable tests derived directly from the OpenAPI contract. Do not implement API handlers, domain behavior, database schema, or frontend code in this task.

Domain, HTTP behavior, and PostgreSQL acceptance scenarios are recorded in [`api-test-plan.md`](./api-test-plan.md). Keep them as the source for later test-first backend work; do not fake application behavior with test-only stubs to make those scenarios pass.

## Repository findings

- Initially there was no application source tree, backend package, established runtime command, or test database setup; the HTTP test readiness work below adds the app/test skeleton and a disposable PostgreSQL test database without implementing endpoint behavior.
- The backend stack in the design is Python/FastAPI with PostgreSQL and Liquibase; frontend is React/TypeScript/Vite.
- Pytest and the OpenAPI contract validator are configured in the repository root. The current suite can run without application code or Docker.

## Test tooling

- Python 3.12 or newer.
- Pytest with project configuration in `pyproject.toml`.
- `ruamel.yaml` to reject duplicate YAML mapping keys.
- `openapi-spec-validator` to validate the OpenAPI 3.1 document.
- Test dependencies are listed in `requirements-test.txt`; run instructions are in the root `README.md`.

## Tasks

1. Review the existing OpenAPI contract tests and extend coverage for every declared operation, method, parameter, response status, and reusable error schema that can be checked without running the application.
2. Add static schema checks for the agreed routes, session filters, answer/rating validation, next-card variants, and idempotency declarations from `api-test-plan.md`.
3. Keep the suite runnable with `python -m pytest` and `python -m pytest -m contract`; do not introduce application or database dependencies into the contract-only suite.
4. Report the exact commands run and results. Leave HTTP, domain, and PostgreSQL tests as planned scenarios until their application interfaces and database fixture exist.

## HTTP test readiness

**Status:** `HTTP TESTS WRITTEN` — prerequisites through step 4 are complete, and step 5 (HTTP acceptance tests) is done. The tests were written before the endpoint behavior; the API is now implemented and the suite passes.

HTTP API acceptance tests run in-process through Starlette `TestClient` against the FastAPI app ([D-024](./decisions.md)); no live server is started. Development stays test-first ([D-023](./decisions.md)). The prerequisites below must be completed in order before the first HTTP behavior test from [`api-test-plan.md`](./api-test-plan.md) is written. They provide test infrastructure only: none of them implements endpoint behavior, and none may add test-only stubs that make planned scenarios pass.

1. **Select the HTTP test approach — complete (D-024).** Use in-process Starlette `TestClient`; do not launch a server.
2. **Application factory and router skeleton — complete.**
   - Add a backend package and a factory (for example `create_app(settings)`) that builds the FastAPI app and mounts the Decks router under `/api/v1/decks`.
   - The router declares no Decks endpoint behavior yet; operations are added only test-first, one behavior at a time.
   - Add FastAPI and its `TestClient` dependency (`httpx2>=2,<3`, with `starlette>=1.2` so `TestClient` uses `httpx2` rather than the deprecated legacy `httpx` fallback) to the backend/API dependency set, not to the contract-only `requirements-test.txt`.
   - Check: the factory builds an app in a test without network or database access; `python -m pytest -m contract` still runs without FastAPI or PostgreSQL installed.
3. **Client fixture and dependency wiring — complete.**
   - Add an `api` test fixture that creates the app through the factory and yields a `TestClient` used as a context manager, so startup/shutdown run per test scope.
   - Provide the common test context headers from `api-test-plan.md` (`X-User-Id`, `X-Learning-Language`, `X-Interface-Locale`, `X-CEFR-Level`, `X-Device-Timezone`, `X-Local-Date`) as defaults that a scenario can override.
   - Define the injection points tests may control through settings or FastAPI dependency overrides: the clock and the database connection/session provider. Overrides supply real infrastructure under test control, not fake domain results.
   - Check: a test using the fixture can issue a request to the app and receive a response from the framework (for example a `404` for an undeclared route), without implementing any Decks operation.
4. **PostgreSQL test database and test-state isolation — complete.**
   - Provide a PostgreSQL test database with the schema applied by the existing Liquibase changelogs (bootstrap, then migrations), not by an alternative schema definition.
   - Add a database fixture that gives each test isolated, reproducible state and loads controlled test data (quota, vocabulary, accepted answers, near-answer threshold) separately from production content (D-013).
   - Wire the database fixture into the app through the injection point from step 2. Tests needing it are marked `postgres` (and `api` when they go through HTTP).
   - Check: two tests that write data do not observe each other's state, and the contract suite still runs without PostgreSQL.

### Approved implementation decisions

See [D-024 through D-026](./decisions.md): use in-process `TestClient`, package path `modules/decks/backend/decks_api`, synchronous endpoints with psycopg 3/plain SQL, and a dedicated Compose-provisioned PostgreSQL test database migrated with the existing Liquibase files. Use one transaction per test and roll it back after the client closes. The test connection and app connection dependency must share that transaction so requests see fixtures and rollback remains effective. Keep runtime/API test dependencies separate from contract-only dependencies.

5. **HTTP acceptance tests — complete.** `modules/decks/tests/api/test_*.py` cover the HTTP layer of API-01 to API-12 and CT-02 to CT-13 and CT-15 to CT-28. Responses are validated against `openapi.yaml`, and persistence effects are checked through the shared test transaction. CT-14 (concurrency) and the API-13 weighted-selection rules stay in the PostgreSQL and unit layers. The tests rely on these user-confirmed conventions ([D-027 to D-031](./decisions.md)):
   - Tag filter values and `AvailableFilters.tags` are `vocabulary_tag.tag_key` values.
   - The CT-13 test completes a session by writing `status = 'complete'` in the database, because no API operation completes a session.
   - Answer and rating timestamps come from the injected clock (`get_clock`), not from the database `now()`.
   - A failed connection (`psycopg.OperationalError`) maps to `503 DEPENDENCY_UNAVAILABLE`.
   - Unspecified behaviors that are deliberately not asserted: the `rating` field in an idempotent answer replay, and the `409` code for `next-card` while a card awaits an answer.

The endpoint implementation is complete. The remaining planned backend check is CT-14, the concurrent reservation test; local backend launch infrastructure is tracked separately in [backend-launch-handoff.md](./backend-launch-handoff.md).

## Backend implementation

**Status:** `IN REVIEW` — all operations of `openapi.yaml` and backend local launch infrastructure are implemented; the full test suite passes. CT-14, the concurrency acceptance test, remains open.

- `context.py` — validates the context headers (`400 INVALID_CONTEXT`); `problems.py` — Problem Details for every error, `psycopg.OperationalError` → `503` (D-030).
- `schemas.py` — strict request bodies (unknown properties, type coercion, duplicate filter values → `422`).
- `domain/` — answer evaluation (case folding + Levenshtein), review priority and weighted draw (D-018), calendar period boundaries. Covered by `modules/decks/tests/unit/test_domain_policies.py`.
- `service.py` — plain-SQL operations; each runs in `connection.transaction()` and raises domain errors inside it, so rejected requests persist nothing. Card reservation locks the batch row (`SELECT … FOR UPDATE`) to serialize quota use.

Behaviors the packet leaves open, implemented as follows (please confirm or adjust):

1. An unknown tag key in session filters returns `422 VALIDATION_ERROR` (field `filters.tags`), because filters are stored by tag ID; unknown parts of speech are stored and simply match nothing.
2. A missing or over-long `Idempotency-Key` returns `400 INVALID_CONTEXT`.
3. `next-card` while the current card awaits an answer returns `409 CARD_NOT_ASSESSED` (D-031 leaves the code open); an `abandoned` session returns `409 SESSION_NOT_ACTIVE`; answering a card in a non-active session returns `409 SESSION_NOT_ACTIVE` (identical replays still succeed).
4. `Session.current_card` is the latest card of the session while it is awaiting an answer or assessed but unrated, so a resumed client can finish rating; it is `null` once rated.
5. Idempotency keys are stored as-is in the globally unique `answer_assessment.idempotency_key` (database schema); a key already used by another user returns `409 IDEMPOTENCY_KEY_REUSED` without disclosing anything.
6. `GET /filters` uses today's batch CEFR snapshot when a batch exists, else `X-CEFR-Level`; only active items with an accepted answer in the interface locale contribute. Card selection likewise requires an accepted answer in the session locale.
7. `GET /progress` filters attempts by the current `X-CEFR-Level` against each batch's CEFR snapshot (progress is separated by CEFR level); interface locale does not partition it.
8. A malformed `sessionId`/`cardId` (not a UUID) is treated as not found (`404`).

9. Health probes are mounted at the application root, not under `/api/v1/decks` and not in `openapi.yaml` (they are operational, not part of the client contract): `GET /health/live` → `200 {"status":"ok"}` without touching the database; `GET /health/ready` → `200` when the database is reachable and `decks_settings` is loaded, else `503` Problem Details with `DEPENDENCY_UNAVAILABLE` (unreachable/unconfigured database) or `NOT_READY` (schema missing, missing grants, or no settings row). Covered by `modules/decks/tests/api/test_health.py`.

Not done in the backend test plan: the CT-14 concurrency test (it needs committed data outside the rollback-only fixture). The Dockerfile and structured logging are now implemented as part of the completed [backend launch handoff](./backend-launch-handoff.md).

## Acceptance checks (contract test handoff)

- Duplicate YAML keys fail the contract suite.
- The OpenAPI 3.1 validator accepts the complete specification.
- Contract tests fail when a documented route, schema property, status, or selected decision changes unexpectedly.
- `python -m pytest -m contract` runs with only `requirements-test.txt`; it does not require FastAPI or PostgreSQL.

## Handoff gate

**Current state:** The initial test-harness handoff is complete. The Decks API and local backend launch are implemented; the broader backend plan remains `IN REVIEW` for CT-14. The frontend has a separate [implementation plan](./frontend-implementation-plan.md) marked `READY FOR CLAUDE`, scoped to the welcome/practice-start screen; card practice and history remain later tasks.
