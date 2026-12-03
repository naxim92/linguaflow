# Decks — frontend implementation plan

**Status:** `IN REVIEW`

## Handoff scope

Implement the minimum working Decks web prototype using React, TypeScript, and Vite. **This handoff covers only the welcome/practice-start screen.** Card practice, progress history, and production deployment are later separate tasks. The frontend uses the existing Decks API and does not implement authentication, user settings, vocabulary management, answer evaluation, or scheduling.

This plan is separate from [`implementation-plan.md`](./implementation-plan.md), which records backend and API test work. The frontend requirements are in [`frontend.md`](./frontend.md), the wire contract is [`openapi.yaml`](./openapi.yaml), and module behavior is in [`spec.md`](./spec.md).

## Repository findings and implementation boundaries

- There is no frontend package, frontend Docker image, or web service in `compose.yaml` yet.
- The API is implemented under `/api/v1/decks`; local development exposes it at `http://localhost:8000` and supplies a dev-only learner context when configured.
- API requests require learner context: user ID, learning language, interface locale, CEFR level, device timezone, and local date. The frontend must obtain user preferences from a replaceable application-context adapter. For the standalone prototype, use explicit development configuration; do not create a user-settings screen or persist global preferences in Decks.
- Translation-prompt locale is the same as interface locale. Read the IANA timezone and local calendar date from browser/system regional settings for each request.
- The backend is authoritative for quota, session/card state, answer assessment, canonical answer, rating persistence, and progress summaries.
- `compose.yaml` is intentionally backend-only today. Add a real web service only after the frontend image and runtime configuration exist; do not add a placeholder service.

## Test strategy and stack

- **Runtime/toolchain:** Node.js 24 LTS, npm, React, TypeScript, and Vite. Node 24 remains an LTS line and meets Vitest's current minimum of Node 22.12 and Vite 6.4 ([Node.js release schedule](https://nodejs.org/en/about/previous-releases), [Vitest guide](https://vitest.dev/guide/)).
- **Component tests:** Vitest + React Testing Library + `user-event` in `jsdom`. Assert visible behavior through accessible roles and labels, rather than component internals. React Testing Library is designed for this user-facing testing style ([documentation](https://testing-library.com/docs/react-testing-library/intro/)).
- **Integration tests:** Vitest + MSW. Exercise the welcome screen, its data-loading/API adapter, and real HTTP request construction together while intercepting requests at the network boundary. Cover successful data, empty data, and API failures ([MSW documentation](https://mswjs.io/docs/)).
- **Contract checks:** the existing Python contract suite remains the authoritative OpenAPI validation; do not duplicate it in JavaScript. Generate TypeScript API types from `openapi.yaml` with `openapi-typescript` and run TypeScript checks so frontend request/response use stays aligned with the contract ([openapi-typescript](https://openapi-ts.dev/)).
- **E2E:** Playwright Test in Chromium for a browser-level welcome-screen smoke flow. Mock HTTP responses deterministically at the browser boundary; cover only the welcome screen in this phase. Playwright is a browser test runner with isolated tests and browser automation ([documentation](https://playwright.dev/docs/intro)).
- **Test-first phase boundary:** the test-only task has scaffolded the test tooling and written component, integration, and E2E tests for the welcome/practice-start screen. The current implementation task makes only those welcome-screen assertions pass. Do not implement card practice, progress history, or their tests in this handoff.

Tests for card practice and progress history are complete in the separate [`frontend-remaining-screens-test-handoff.md`](./frontend-remaining-screens-test-handoff.md). Their screen implementations remain separate follow-up tasks and do not widen the current welcome-screen implementation scope.

### Welcome-screen test scope

The welcome screen is the previously agreed practice-start screen. Tests may cover:

- Daily quota is loaded and displayed.
- Available tag and part-of-speech filters are loaded and selectable; empty selection starts an unfiltered session.
- Today's unfinished sessions are displayed and can be selected for resume.
- A new session request includes selected filters and uses API response as authoritative.
- Loading, no unfinished sessions, quota exhausted, no matching content, and API error states are clear and accessible.
- Learner context headers include the replaceable dev context plus browser/system timezone and local date.

The tests stop at the welcome screen's start/resume action boundary. They do not assert card UI, answer entry/assessment, rating, next-card behavior, history, or user settings screens. Those belong to a later task after the welcome screen is implemented.

## Ordered implementation tasks

### 1. Scaffold the frontend package — complete

- Add a standalone React + TypeScript + Vite application in `modules/decks/frontend`.
- Add strict TypeScript settings, formatting/lint commands, Vitest with React Testing Library, MSW, and Playwright. Keep frontend dependencies and commands separate from the Python backend.
- Generate API TypeScript declarations from `docs/modules/decks/openapi.yaml` and provide an explicit script/check for regeneration and typechecking.
- Add a small app shell with routes/navigation for Practice, History, and return-to-practice behavior.
- Keep the API base URL configurable. Use a Vite development proxy for `/api/v1/decks` and `/health` during local development; ensure the built static app can receive its API base URL from deployment configuration.

**Check (reported by Claude Code):** clean dependency install, typecheck, lint, and production build succeeded with Node 24.23.0. The frontend can be built without building the API image.

### 2. Add the request-context and API client boundary — complete (in review)

- Define a typed context adapter for user identity, learning language, interface locale, and CEFR level. Use replaceable development values until the hosting app/account module provides them.
- Derive `X-Device-Timezone` with the browser's IANA timezone and `X-Local-Date` from the current date in that timezone. Recompute these for requests rather than caching yesterday's date across a local midnight.
- Implement a typed API client from `openapi.yaml` (generated types or maintained types checked against the contract) that sends the common headers consistently and handles Problem Details by HTTP status and `code`.
- Configure local proxying so browser requests work without opening the API to arbitrary origins. If production uses a separate frontend/API origin, add an explicit configurable CORS allowlist to the backend as part of deployment wiring.

**Check:** welcome-screen integration tests cover header construction, local date/timezone, Problem Details parsing, API base configuration, and the required welcome endpoint requests. Answer idempotency is tested with the later card-practice task.

### 3. Test-first welcome-screen phase — complete

- Add component tests for welcome-screen content and user actions, integration tests using MSW for the daily-batch, filters, sessions, and create-session requests, and Playwright E2E coverage for the browser welcome screen.
- Add only a minimal application shell and empty welcome-screen stub needed to execute the test suite. Leave the feature assertions failing red until the separate welcome-screen implementation task.
- Do not implement the practice-start screen, card screen, history screen, or user preference UI in this task.
- Keep API contract verification in the existing backend contract suite; this phase checks generated frontend types rather than creating a duplicate OpenAPI validator.

**Check (reported by Claude Code):** API type generation, typecheck, lint, format check, and build pass. `npm run test:unit` executes 24 tests (13 component, 11 integration) and all 24 fail on missing welcome UI; `npm run test:e2e` executes three Chromium tests and all three fail on missing welcome UI. As a control, a temporary implementation passed all 27 tests and was removed. No test collection, type, or browser-launch failures remain.

### 4. Implement the welcome/practice-start screen — complete (in review)

- Load and display today's quota using `GET /daily-batch`.
- Load available tags and parts of speech using `GET /filters`.
- Load today's sessions using `GET /sessions`; show unfinished sessions and allow the learner to resume one.
- Keep optional tag and part-of-speech filters on this screen. Starting a new session calls `POST /sessions` with the selected filters; empty selections mean no filters.
- Show loading, empty, quota-exhausted, no-matching-content, and API-error states with a clear recovery action where one exists.

**Check:** screen tests cover initial load, session resume, filtered and unfiltered session creation, no unfinished sessions, exhausted quota, and API errors.

**Check (reported by Claude Code):** without modifying any test, `npm run test:unit` passes 24/24 (13 component, 11 integration) and `npm run test:e2e` passes 3/3 in Chromium; typecheck, lint, format check, and build pass. Run with Node 26.13.1 (the only Node available locally; package `engines` asks for 24). `App` keeps start/resume callbacks as no-ops until the card-practice task adds the next screen.

### 5. Build the card-practice flow — implemented on user request (in review)

- On session entry or resume, fetch the session state with `GET /sessions/{sessionId}` before reserving another card. This recovers a card when a previous `next-card` response was lost.
- Reserve a card with `POST /sessions/{sessionId}/next-card`. Render terminal results distinctly: session complete, daily limit reached, or no matching words.
- Submit the learner's answer with `POST /cards/{cardId}/answer`; render the backend's exact/near/incorrect result and canonical answer. Do not compare or transform the answer in the client.
- After assessment, require a 1–5 difficulty rating through `PUT /cards/{cardId}/rating` before proceeding. Provide no skip control. Show the canonical answer with the assessment and do not repeat it on later cards.
- Disable duplicate actions while requests are pending. Keep answer/rating state available after transient failures, communicate whether saving was confirmed, and retry writes according to the API idempotency rules.
- When resuming a session with an assessed but unrated current card, restore enough state to finish the rating step without submitting a second assessment.

**Check:** flow tests cover exact/near/incorrect rendering, canonical answer, rating required before advance, no skip action, retry behavior, response-loss recovery, resume states, and each terminal result.

**Check (reported by Claude Code):** implemented against the approved red tests (D-036) without changing any test: `CardPracticeScreen.test.tsx` and `CardPracticeScreen.integration.test.tsx` (33 tests) and `e2e/card-practice.spec.ts` (3 Chromium) pass. Resolved behavior details are recorded as D-038.

### 6. Build the progress history screen — implemented on user request (in review)

- Add day, week, and month selectors backed by `GET /progress?period=...`.
- Present attempt counts, outcomes, success rate, and mean difficulty from the API response; do not calculate alternative progress metrics in the UI.
- Handle null rates/ratings, empty history, loading, and API errors.

**Check:** screen tests cover each period, empty history, null aggregate values, loading, and API errors.

**Check (reported by Claude Code):** `ProgressScreen.test.tsx` and `ProgressScreen.integration.test.tsx` (16 tests) and `e2e/progress.spec.ts` (1 Chromium) pass unchanged.

### 7. Apply accessibility and responsive behavior

- Ensure all actions work by keyboard, controls have visible focus and accessible labels, and state changes are announced to assistive technology.
- Pair assessment colors with text/icons and keep long words/translations readable on narrow screens.
- Verify all three screens at narrow and desktop viewport sizes.

**Check:** automated accessibility checks cover key routes; manual keyboard and responsive review is recorded in the handoff.

### 8. Package and run the full prototype locally — implemented on user request (in review)

- Add a separate frontend Docker image that serves the production build as static files.
- Add a real `web` service to `compose.yaml` with a documented loopback URL and API configuration. Keep the API/database services and dev-only identity behavior as documented.
- Document standalone frontend development, Compose startup, configuration of the API base URL, and the boundary between temporary dev context and future account-module integration.

**Check:** Compose configuration builds and starts both services; the browser can load the frontend and complete a practice flow against the local seeded API.

**Check (reported by Claude Code):** `docker compose up --build -d --wait` (isolated project, ports overridden to 18000/18080) brought `db`, `bootstrap`, `migrate`, `seed`, `api`, `web` up healthy. A Chromium smoke run loaded the welcome screen from the web origin, read quota/filters/sessions from the cross-origin API, and created a session (`POST /sessions` 201) with no console errors; after `down`/`up` the session persisted and Liquibase ran 0 new changesets. The practice flow past the welcome screen is not implemented yet (task 5). Backend CORS allowlist (D-037) is covered by `modules/decks/tests/api/test_cors.py` and `tests/runtime/test_settings.py`.

## Acceptance criteria

- A learner can see daily quota, unfinished sessions, and optional filters on the practice start screen; they can start or resume a session.
- The card flow is answer → backend assessment/canonical answer → required difficulty rating → next card. There is no skip action and later cards do not repeat the prior canonical answer.
- Session state, quota, assessments, canonical answers, ratings, and history come from the backend.
- Pending writes are not reported as saved until confirmed; answer retries reuse the same idempotency key and payload.
- Day/week/month progress views handle empty, null, loading, and error states.
- Browser/system regional settings determine the timezone and local date sent to the backend. User preference screens/settings remain outside Decks.
- Keyboard use, accessible announcements, non-color assessment cues, and narrow-screen layouts work across all three screens.
- The frontend builds and runs independently from the backend image, and its API base URL is configurable for local and deployment environments.

## Handoff gate

The user has approved the product behavior and explicitly requested that the relevant statuses be moved to `READY FOR CLAUDE`. This handoff is ready to implement the request-context/API client boundary and welcome/practice-start screen only. Card practice, history, CORS/deployment wiring, and the full Compose web service remain later tasks. Follow the repository's test-first workflow; make the 24 component/integration tests and three Playwright tests pass without adding tests for later screens.
