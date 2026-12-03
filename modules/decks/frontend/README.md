# Decks frontend

Standalone React + TypeScript + Vite client for the Decks module. Design:
[`docs/modules/decks/frontend.md`](../../../docs/modules/decks/frontend.md); plan:
[`frontend-implementation-plan.md`](../../../docs/modules/decks/frontend-implementation-plan.md).

**Status:** test-first phase. The welcome (practice-start) screen tests are written; the screen,
the HTTP adapter (`src/api/client.ts`) and start/resume navigation are stubs, so the welcome tests
are expected to fail until the welcome-screen implementation task.

## Requirements

Node.js 24 LTS (`.nvmrc`) and npm. Dependencies are separate from the Python backend.

## Commands

| Command                    | What it does                                                                                                          |
| -------------------------- | --------------------------------------------------------------------------------------------------------------------- |
| `npm ci`                   | Clean install; `postinstall` generates the API types.                                                                 |
| `npm run api:generate`     | Generates `src/api/generated/decks.ts` from `docs/modules/decks/openapi.yaml` (`openapi-typescript`).                 |
| `npm run typecheck`        | Regenerates the API types, then runs `tsc -b` (app, tests/E2E, config projects).                                      |
| `npm run lint`             | ESLint.                                                                                                               |
| `npm run format:check`     | Prettier check (`npm run format` writes).                                                                             |
| `npm run test:unit`        | Vitest component (`*.test.tsx`) and MSW integration (`*.integration.test.tsx`) tests in jsdom.                        |
| `npm run test:e2e:install` | Downloads Playwright Chromium (once per machine).                                                                     |
| `npm run test:e2e`         | Playwright Chromium against the Vite dev server; all API calls are answered by `page.route`.                          |
| `npm run dev`              | Vite dev server; proxies `/api/v1/decks` and `/health` to `DECKS_API_PROXY_TARGET` (default `http://localhost:8000`). |
| `npm run build`            | Typecheck and production build to `dist/`.                                                                            |

The generated types are not committed (`src/api/generated/` is ignored). The repository's Python
contract suite remains the authoritative OpenAPI validation; the frontend only typechecks against
the generated declarations.

## Configuration

| Variable                           | Default                 | Purpose                                            |
| ---------------------------------- | ----------------------- | -------------------------------------------------- |
| `VITE_DECKS_API_BASE_URL`          | `/api/v1/decks`         | Decks API base URL used by the browser.            |
| `VITE_DECKS_DEV_USER_ID`           | `local-dev-user`        | Replaceable development learner context.           |
| `VITE_DECKS_DEV_LEARNING_LANGUAGE` | `en`                    | 〃                                                 |
| `VITE_DECKS_DEV_INTERFACE_LOCALE`  | `ru-RU`                 | 〃                                                 |
| `VITE_DECKS_DEV_CEFR_LEVEL`        | `A1`                    | 〃                                                 |
| `DECKS_API_PROXY_TARGET`           | `http://localhost:8000` | Dev-server proxy target (not sent to the browser). |

Defaults match the backend's `DECKS_DEV_*` values. Timezone and local date are not configured:
they are read from the browser's regional settings for every request.

## Welcome-screen test contract

The tests describe the screen through accessible roles and names that the implementation must
provide:

- `region` named _learning context_ (learning language, interface locale, CEFR level) and
  _daily quota/allowance_ (used, remaining, limit);
- `group`s named _tags_ and _parts of speech_ containing one `checkbox` per available value;
- `button` _Start new session_; `list` named _unfinished sessions_ with a _Resume_ `button` per
  active session; text _No unfinished sessions_ when there are none;
- `status` containing _loading_ while loading; `alert` on API errors, with a _Try again_/_Retry_
  `button` for load failures;
- exhausted quota: text such as _daily limit reached_ and a disabled start button; no content for
  the context (empty `GET /filters`): text such as _no matching words_.

`WelcomeScreen` hands off through `onSessionStarted(session)` (the `POST /sessions` response) and
`onResumeSession(sessionSummary)`; integration tests assert these callbacks receive the API
session / session summary. E2E stops at the same boundary: start must send `POST /sessions` with
the selected filters, and resume must not send `POST /sessions`. Routes after start/resume belong
to the later card-practice task; card practice and history are not tested in this phase.
