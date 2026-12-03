# Claude Code handoff — tests for remaining Decks screens

**Status:** `DONE`

## Objective

Extend the existing frontend test suite with test-first component, API integration, and browser E2E tests for card practice and progress history. Do not implement either screen's user-facing behavior in this task. The resulting tests should run and fail only on the missing screen behavior, ready for separate implementation tasks.

The welcome/practice-start tests are already in [`modules/decks/frontend`](../../../modules/decks/frontend/README.md). Keep them intact and passing in their existing red state. The full product behavior is documented in [`frontend.md`](./frontend.md), the API wire contract in [`openapi.yaml`](./openapi.yaml), and the test stack in [`frontend-implementation-plan.md`](./frontend-implementation-plan.md).

## Scope

Use the existing frontend package and stack: Node 24/npm, React, TypeScript, Vite, Vitest, React Testing Library, `user-event`, `jsdom`, MSW, Playwright Chromium, and types generated from the checked-in OpenAPI contract.

Add only the following test coverage:

### Card practice

- **Component tests:** load/resume a session; render an awaiting-answer card; submit the learner's exact text; display backend exact/near/incorrect assessments with text in addition to color and show the backend canonical answer; require a 1–5 difficulty rating after assessment; advance only after a saved rating; show distinct `session_complete`, `daily_limit_reached`, and `no_matching_words` results; show loading and retryable errors; keep answer/rating pending state when a save is not confirmed; provide no skip action.
- **Resume/state tests:** if `GET /sessions/{sessionId}` returns an `awaiting_answer` current card, display it without requesting another card. If `current_card` is null, reserve the next card. If the current card is `assessed` but unrated, allow the learner to finish rating without submitting a second answer; the current API does not return the prior assessment payload in `Session.current_card`, so do not invent assertions that require its canonical answer/outcome to be restored after reload.
- **Integration tests with MSW:** exercise the real frontend API adapter and card feature for `GET /sessions/{sessionId}`, `POST /sessions/{sessionId}/next-card`, `POST /cards/{cardId}/answer`, and `PUT /cards/{cardId}/rating`. Verify context headers, unchanged answer body, an idempotency key that is reused with the exact same payload on retry, rating payload, Problem Details handling, and that the client fetches session state after uncertain `next-card` response before it can reserve again.
- **E2E tests with Playwright:** open `/sessions/{sessionId}` and cover one browser flow through prompt → assessment → rating → next card, plus at least one terminal result. Assert visible/accessibility behavior and network requests. Stub endpoints with deterministic `page.route` responses; do not require a PostgreSQL database.

### Progress history

- **Component tests:** render selectable day/week/month views, request the chosen period, display attempts, successful attempts, outcome counts, success rate, and mean difficulty from the API response; handle empty data, `null` success rate, `null` mean difficulty, loading, and retryable errors.
- **Integration tests with MSW:** use the real frontend API adapter for `GET /progress`, verify the selected `period` query and context headers, and cover success, empty/null aggregates, and Problem Details failures.
- **E2E tests with Playwright:** open `/progress`, verify the default day view, switch to week and month, and assert the selected-period requests and visible summary. Mock API responses at the browser boundary; do not require PostgreSQL.

The route conventions `/sessions/{sessionId}` and `/progress`, and day as the initial history period, are recorded in D-036. E2E tests may depend on minimal app-shell route stubs so the page loads, but may not implement the screens.

## Contract and scope boundaries

- Continue using generated TypeScript types from `docs/modules/decks/openapi.yaml`; the existing Python contract suite remains authoritative. Do not add a duplicate JavaScript OpenAPI validator.
- Use response fields and result variants exactly as defined by OpenAPI. In particular, render backend outcomes and aggregates; do not calculate answer correctness or progress metrics in the client.
- Do not modify backend behavior, OpenAPI schemas, production seed data, or the existing welcome-screen tests to make the new tests pass.
- Do not implement screen layout, API-backed hooks, answer evaluation, rating persistence logic, history aggregation, app routing beyond minimal stubs, user settings, or authentication. Minimal empty component stubs and API method signatures/stubs are allowed so tests compile and fail at behavior assertions rather than test collection.
- Add no tests for the welcome screen, user/account settings, or deployment/Compose in this task.

## Evidence and report

Claude Code reported: `npm run api:generate`, `npm run typecheck`, `npm run lint`, and `npm run format:check` pass on Node 24.23.0. `npm run test:unit` executes 73 tests (24 welcome, 33 card-practice, 16 progress) and all fail on missing screen UI or the intentionally stubbed HTTP adapter. `npm run test:e2e` executes seven Chromium tests and all fail on missing screen UI. No import, type, test collection, or browser-launch failures were reported. A temporary implementation passed all 49 new tests and was removed; no card-practice or progress-history behavior was implemented.
