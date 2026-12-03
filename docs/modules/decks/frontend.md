# Decks — web frontend design

**Status:** `READY FOR CLAUDE`

Implementation work is outlined in [`frontend-implementation-plan.md`](./frontend-implementation-plan.md) (`READY FOR CLAUDE`), scoped to the welcome/practice-start screen.

## Proposed stack and boundary

Use React, TypeScript, and Vite for the browser client. Build it as a separate Docker image from the API, serving the compiled static application. The frontend talks only to the versioned Decks backend API; it does not access PostgreSQL or duplicate answer comparison, scheduling, or daily-limit logic.

Global application context supplies user identity/session credentials, learning language, interface locale, and current CEFR level. User preferences, including the preferred language for the interface and translation prompts, belong to the user account module; the translation prompt language is the same as the interface locale. The client reads the browser/system regional timezone setting to determine the local calendar date for the daily batch and sends that date with the device's IANA timezone ID to the backend. Until global authentication and user settings are integrated, standalone development supplies temporary values through replaceable development configuration. The client should not own application-wide settings.

The minimum working prototype has three screens: practice start, card practice, and progress history.

## Screens and interaction

### Practice entry

- Show current learning language, interface locale, and CEFR level from global context.
- Show daily unique-word allowance used/remaining.
- Show unfinished sessions that can be resumed.
- Show optional session filters by tags and parts of speech on this screen. Empty selections mean no filters.
- Let the learner start a new session from this screen using the selected filters, within the remaining daily quota.
- Explain when the allowance is exhausted or no content matches the filters.

### Card practice

- Present the learning-language word and a text field for the translation in the current interface locale.
- Submit answer to the backend and render the API's assessment: green exact, yellow near, red incorrect.
- Display the canonical answer supplied by the backend.
- After assessment, provide a difficulty rating from 1 (easy) to 5 (very difficult); do not infer this rating from correctness.
- The interaction sequence is answer entry, assessment with the canonical answer, difficulty rating, then the next card. Do not provide a skip action. Show the canonical answer as part of the assessment only; do not repeat it later in the session.
- Show progress through the current session and remaining daily quota.
- Support resuming an unfinished session and creating another filtered session within the same daily quota.

### Progress history

- Provide selectable day, week, and month views.
- Present attempts, answer outcomes, and difficulty ratings using backend summaries.
- Clearly represent empty history and loading/error states.

## Client state and resilience

- Treat backend responses as authoritative for session state, current card, answer result, remaining quota, and history.
- Keep a pending answer/rating available while retrying transient failures; show whether the backend confirmed the save.
- Prevent duplicate submit interaction while a request is pending. Use backend idempotency support for retries.
- If learning language or CEFR changes globally, request context afresh. Existing batch/session resumes with its saved CEFR snapshot as returned by the backend.
- If interface locale changes, use the new global locale for a new session. An open session continues using the locale snapshot from its creation until it ends. The server returns content in the locale associated with the session.
- Determine the current daily date from the device's regional timezone settings. Send the IANA timezone ID and local date with daily-batch requests so the backend can enforce and persist the same day boundary.
- Do not locally transform answer strings before submission. Whitespace and punctuation are significant; case handling is performed by the backend.

## Accessibility and presentation

- Assessment must not rely on color alone: include text/icons for exact, near, and incorrect results.
- Keep answer input and rating controls keyboard-operable, with visible focus and accessible labels.
- Clearly announce assessment and save status to assistive technology.
- Support longer words and translations without clipping; allow responsive use on narrow screens.

## Frontend acceptance checks

- A learner can see the quota and unfinished sessions, choose optional filters, start or resume a session, submit an answer, view the assessment and canonical answer, rate difficulty, and proceed.
- Card practice follows answer → assessment/canonical answer → rating → next card; there is no skip action and the canonical answer is not repeated later.
- UI renders the backend's exact/near/incorrect result without attempting its own comparison.
- Session filtering, batch size, remaining quota, and resumption reflect backend state.
- History renders day/week/month summaries and handles empty/loading/error states.
- UI is usable by keyboard and communicates assessment without color alone.
- The three prototype screens are practice start, card practice, and progress history.
- Frontend can be built and served independently from the backend image, configured with the API base URL at deployment time.
