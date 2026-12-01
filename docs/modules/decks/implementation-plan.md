# Decks — test implementation plan

**Status:** `READY FOR CLAUDE`

## Handoff scope

Implement the test suite before implementing Decks application behavior. This handoff covers test tooling and executable tests derived directly from the OpenAPI contract. Do not implement API handlers, domain behavior, database schema, or frontend code in this task.

Domain, HTTP behavior, and PostgreSQL acceptance scenarios are recorded in [`api-test-plan.md`](./api-test-plan.md). Keep them as the source for later test-first backend work; do not fake application behavior with test-only stubs to make those scenarios pass.

## Repository findings

- There is no application source tree, backend package, established runtime command, or test database setup.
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

## Acceptance checks

- Duplicate YAML keys fail the contract suite.
- The OpenAPI 3.1 validator accepts the complete specification.
- Contract tests fail when a documented route, schema property, status, or selected decision changes unexpectedly.
- The full current test command runs without FastAPI or PostgreSQL installed.

## Handoff gate

**Current state:** `READY FOR CLAUDE` for test implementation only. The user approved this test task. The Decks application remains unimplemented and is outside this handoff.
