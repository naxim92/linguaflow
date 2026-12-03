# Decks frontend

Standalone React + TypeScript + Vite client for the Decks module. Design:
[`docs/modules/decks/frontend.md`](../../../docs/modules/decks/frontend.md); plan:
[`frontend-implementation-plan.md`](../../../docs/modules/decks/frontend-implementation-plan.md).

**Status:** the three prototype screens are implemented — practice start
(`src/features/welcome`), card practice (`src/features/cards`) and progress history
(`src/features/progress`) — and pass the test contracts below. The HTTP adapter is
`src/api/client.ts`.

Routes (D-036): welcome at `/`, card practice at `/sessions/{sessionId}`, progress history at
`/progress`. `src/routes.ts` maps paths to screens and navigates with `history.pushState`;
start/resume open the session's route. The nginx image falls back to `index.html` for these paths.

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

## Docker image and Compose

`Dockerfile` builds the app (typecheck + Vite build, API types generated from the contract)
and serves `dist/` with unprivileged nginx on port `8080` — static files only, no API proxy.
The root `compose.yaml` runs it as the `web` service; see the root README. Standalone:

```sh
# from the repository root; `contracts` supplies docs/modules/decks/openapi.yaml
docker build --build-context contracts=docs/modules/decks -t decks-web modules/decks/frontend
docker run --rm -p 127.0.0.1:8080:8080 \
  -e DECKS_WEB_API_BASE_URL=http://localhost:8000/api/v1/decks decks-web
```

At container start `docker/40-decks-config.sh` writes `/config.js`
(`window.__DECKS_CONFIG__`) from `DECKS_WEB_API_BASE_URL` and the optional `DECKS_DEV_USER_ID`,
`DECKS_DEV_LEARNING_LANGUAGE`, `DECKS_DEV_INTERFACE_LOCALE`, `DECKS_DEV_CEFR_LEVEL`, so one image
works in any environment. A cross-origin API must list the web origin in its
`DECKS_CORS_ALLOWED_ORIGINS`.

## Configuration

Precedence: deployment value from `/config.js` → build-time `VITE_*` value → default.
`public/config.js` is the empty default used by `npm run dev` and plain static hosting.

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
to the later card-practice task.

## Card-practice test contract

`CardPracticeScreen` takes `api: CardPracticeApi` and `sessionId`. Tests: `CardPracticeScreen.test.tsx`,
`CardPracticeScreen.integration.test.tsx`, `e2e/card-practice.spec.ts`; shared queries in
`src/test/cardPracticeUi.ts`.

- On entry it calls `GET /sessions/{id}` first. An `awaiting_answer` current card is shown without
  `POST next-card`; a null current card is reserved with `POST next-card`; an `assessed` current card
  goes straight to rating (no second answer). After an uncertain `next-card` failure, _Retry_
  re-reads the session before it may reserve again.
- The card prompt is shown as its own text; a `textbox` named _answer_/_translation_ and a `button`
  _Submit_/_Check_. The typed text is sent unchanged. While the answer is being saved the button is
  disabled.
- `region` named _assessment_ shows the backend outcome as text (_exact_, _near_/_almost_,
  _incorrect_/_wrong_) and the backend canonical answer. Neither appears before assessment or on
  the next card.
- `group` named _difficulty_ with `button`s whose names start with 1–5. No enabled _Next
  card_/_Continue_ action until the rating is saved; after it the screen advances on its own or
  through that action (tests accept either). No _skip_ button or link.
- Failed saves show an `alert`; the typed answer / rating step stay. Retrying (a _Retry_/_Try
  again_ button, or the same control again) re-sends the identical payload; answers reuse the same
  `Idempotency-Key`. A new card gets a new key.
- Terminal results: _Session complete_, _Daily limit reached_, _No matching words_ (each distinct).
- `status` _loading_ while loading; `alert` + _Retry_/_Try again_ on load errors.

## Progress-history test contract

`ProgressScreen` takes `api: ProgressApi`. Tests: `ProgressScreen.test.tsx`,
`ProgressScreen.integration.test.tsx`, `e2e/progress.spec.ts`; shared queries in `src/test/progressUi.ts`.

- `radio`s _Day_, _Week_, _Month_; _Day_ is checked initially. Each selection requests
  `GET /progress?period=<period>`.
- `region` named _summary_ shows `label … value` text for _Attempts_, _Successful (attempts)_,
  _Exact_, _Near_, _Incorrect_, _Success rate_ (percent) and _Mean/Average difficulty_, all from
  the API response.
- Null success rate / mean difficulty are shown as not available (for example _—_), never as `0%`,
  `NaN` or `null`; zero attempts shows text such as _No attempts_.
- `status` _loading_ while loading; `alert` + _Retry_/_Try again_ on errors (retries the selected
  period).

E2E runs against the Vite dev server in React StrictMode; repeated idempotent `GET`s are tolerated,
but duplicated writes (`POST`/`PUT`) fail the tests.
