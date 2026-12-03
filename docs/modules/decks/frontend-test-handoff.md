# Claude Code handoff — Decks welcome-screen tests

**Status:** `DONE`

## Objective

Implement the frontend test harness and write test-first coverage for the Decks welcome/practice-start screen, using the approved test stack in [`frontend-implementation-plan.md`](./frontend-implementation-plan.md).

The tests are intentionally written before the screen implementation. They should run and fail on the missing welcome-screen behavior, giving the next task a concrete red suite to make green.

## Scope

Create the standalone frontend package under `modules/decks/frontend` with Node.js 24, npm, React, TypeScript, Vite, Vitest, React Testing Library, `user-event`, `jsdom`, MSW, Playwright Test, and generated API types from `docs/modules/decks/openapi.yaml` using `openapi-typescript`.

Write tests for only the welcome/practice-start screen:

1. **Component tests** — show learning context and daily quota; render optional tags and parts of speech; show unfinished sessions; provide actions for starting a new session and resuming an unfinished session; cover loading, empty, exhausted-quota, no-matching-content, and error states. Assert accessible user-visible behavior.
2. **Integration tests** — run the welcome feature and real frontend API adapter together, intercepting HTTP with MSW. Cover `GET /daily-batch`, `GET /filters`, `GET /sessions`, and `POST /sessions`; verify required context headers, selected filter payloads, response mapping, and Problem Details/error handling. Verify timezone and local date are derived from the browser environment and included in requests.
3. **E2E tests** — use Playwright Chromium against the running Vite application with deterministic browser network routes. Cover welcome-screen load, filter selection, and the start/resume request boundary. Do not navigate into or assert any card-practice or history screen.
4. **Contract linkage** — generate TypeScript API types from the checked-in OpenAPI YAML and make typechecking depend on those generated types. Do not duplicate the existing Python OpenAPI contract validator in JavaScript.

Use OpenAPI schemas and the existing API implementation to confirm exact field names and response variants. The design requirements are in [`frontend.md`](./frontend.md); the selected test layers and future screen boundary are in [`frontend-implementation-plan.md`](./frontend-implementation-plan.md).

## Test-first boundary

- Do not implement the welcome screen's actual layout, data loading, filtering, session creation, or resume behavior.
- A minimal app shell, API/type scaffolding, test setup, and an empty welcome-screen stub are allowed only so the tests compile and execute. The welcome tests must fail because user-visible behavior is absent, rather than failing to import modules or initialize the runner.
- Do not implement or add tests for card practice, answer entry or assessment, difficulty rating, progress history, global settings, or authentication.
- Do not weaken or skip the expected failing tests to make the test command green.
- Keep API contract tests, fixtures, and test-specific configuration in the frontend package except where an existing repository-level OpenAPI check is reused as-is.

## Evidence and report

Run and report exact commands and results for:

- clean frontend dependency installation;
- API type generation and TypeScript typecheck (these should pass);
- formatting/lint checks for added frontend files (these should pass);
- component/integration tests and Playwright welcome-screen tests (they should execute, with expected feature assertions failing red).

Summarize which failures are the intended missing welcome-screen behavior. If a failure instead comes from setup, types, test collection, or browser launch, fix that infrastructure issue before handing off. List changed files and explicitly confirm that no welcome-screen functionality or later screen tests were implemented.
