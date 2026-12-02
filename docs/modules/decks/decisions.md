# Decks — decisions

**Status:** `DRAFT`

| ID | Decision | Rationale |
| --- | --- | --- |
| D-001 | Name the module and top-level domain model `Decks`. | Explicit user instruction. This does not mandate a physical table name. |
| D-002 | Keep authentication and global settings outside Decks; pass user identity, learning language, interface locale, and CEFR as application context. | Supports independent module operation now and shared application services later. |
| D-003 | Use a fixed temporary test identity for standalone development. | Allows a working single-user setup without implementing module-specific authentication. |
| D-004 | Keep one daily batch per user and learning language. | Interface locale and level must not create another daily allowance. |
| D-005 | Daily batch size is a shared quota of unique words across multiple sessions; filters are selected per session and default to none. | Supports session-level tuning while preventing additional quota from being gained by starting another session. |
| D-006 | Do not present a word more than once in the same user's daily batch. | Prevents duplicate exposure when starting another session that day. |
| D-007 | Freeze CEFR level in the daily batch at creation. | A global level change should affect future batches, not alter ongoing practice. |
| D-008 | Use interface locale for translation prompts; it is independent of learning language and may change. | Aligns prompts with the globally selected UI locale and supports multiple locales. |
| D-009 | Answer comparison ignores case only; whitespace, punctuation, and other characters remain significant. | Matches the agreed comma example and makes comparison predictable. |
| D-010 | Use configurable Levenshtein error percentage for yellow results; propose 20% initially, stored in PostgreSQL. | Gives a clear, replaceable typo policy adjustable without user settings. |
| D-011 | Both answer correctness and 1–5 learner difficulty rating affect future word priority. | Uses objective and self-reported recall signals together. |
| D-012 | Use Python/FastAPI for the proposed backend and React/TypeScript/Vite for web. | User approved these choices for the design. |
| D-013 | Use PostgreSQL; Liquibase is the proposed migration mechanism, with reproducible test-data loading kept separate from production content. | Makes schema changes controlled and test datasets reproducible. |
| D-014 | Use shared structured logging with multiple configurable destinations; Decks does not own sink configuration. | Makes logging uniform across future modules and avoids coupling to Elasticsearch or disk. |
| D-015 | The client uses the device's regional timezone settings to determine the daily calendar date and sends the IANA timezone ID and local date to the backend. | Daily allowance follows the learner's device-local day boundary. |
| D-016 | An open session keeps the interface locale selected at session creation; new sessions use the current global locale. | Prevents a prompt-language change from altering an in-progress session. |
| D-017 | An unsupported session `status` query value returns `400 INVALID_FILTER`. | Treats an invalid filter consistently with the API's malformed-filter error contract. |
| D-018 | Review priority is `0.7 * error_score + 0.3 * difficulty_score`, with weighted-random selection weight `1 + 9 * priority_score`; unseen words use neutral score `0.5`. | Gives correctness greater weight while retaining influence from difficulty and a chance to select every eligible word. |
| D-019 | Create sessions at `POST /sessions`; reserve `/filters` for filter lookup. Keep routes resource-oriented under `/api/v1/decks`. | Aligns the OpenAPI paths with the endpoint map. |
| D-020 | `POST /sessions/{sessionId}/next-card` returns `200` for a card and for the three normal terminal outcomes. Missing/out-of-scope resources return `404`; invalid transitions return `409`. | Terminal availability states are expected domain results, not transport errors. |
| D-021 | Answer idempotency keys are unique per user and answer operation. The request fingerprint includes card ID and answer; exact replay returns the stored assessment, key reuse with a different request returns `IDEMPOTENCY_KEY_REUSED`, and a new key for an assessed card returns `CARD_ALREADY_ASSESSED`. Persist the key atomically with the assessment for its lifetime. | Makes retries deterministic and prevents duplicate attempts and cross-card key reuse. |
| D-022 | Empty submitted answers are valid and assess as incorrect; accepted canonical answers must be non-empty. | Preserves whitespace significance while avoiding empty content answers. |
| D-023 | Develop Decks test-first: write executable tests from the approved acceptance criteria before implementing the corresponding behavior, then implement until those tests pass. Do not use test-only stubs or weaken tests to accommodate missing behavior. | Explicit user requirement; keeps implementation anchored to observable, agreed behavior. |
| D-024 | HTTP API acceptance tests call the FastAPI application in-process through Starlette `TestClient`; they do not start a live HTTP server (no uvicorn process, port, or network hop). Tests obtain the app from an application factory and send requests with the common test context headers. D-023 still applies: each HTTP behavior test is written before its behavior is implemented. This decision does not select a database driver/ORM or change any API behavior. | Coordinator decision. Keeps HTTP tests fast and deterministic, lets fixtures control configuration, clock, and database state directly, and exercises the real routing, validation, and error handling defined by the OpenAPI contract. |
| D-025 | Place the Python API package in `modules/decks/backend/decks_api`. Use synchronous FastAPI endpoints and psycopg 3 with plain SQL; expose database connection and clock providers as FastAPI dependencies for test overrides. API tests use a dedicated PostgreSQL test database, apply the existing Liquibase bootstrap and changelog, and isolate each test with a transaction rolled back after the in-process client closes. Keep app/API dependencies separate from the contract-only test requirements. | Coordinator decision. Fits the existing Python/FastAPI and PostgreSQL design, the SQL-first schema/migrations, and makes per-test cleanup safe without DELETE privileges or schema changes. |
| D-026 | Provision the API test database through a separate root-level Docker Compose file with PostgreSQL 17 and the repository-pinned Liquibase 4.31.1 image. The test database is disposable, uses test-only credentials, publishes PostgreSQL on a non-default loopback port, and applies the existing bootstrap and schema changelogs. Tests require an explicit test DSN; the fixture refuses any database that is not clearly identified as a test database. | Coordinator decision. Reuses the repository's verified migration tooling while keeping API test setup isolated from development or production databases. |

## Open decisions

None.
