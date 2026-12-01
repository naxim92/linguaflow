# Decks — web frontend design

**Status:** `DRAFT`

## Proposed stack and boundary

Use React, TypeScript, and Vite for the browser client. Build it as a separate Docker image from the API, serving the compiled static application. The frontend talks only to the versioned Decks backend API; it does not access PostgreSQL or duplicate answer comparison, scheduling, or daily-limit logic.

Global application context supplies user identity/session credentials, learning language, interface locale, and current CEFR level. The client also reads the device's regional timezone setting to determine the local calendar date for the daily batch and sends that date with the device's IANA timezone ID to the backend. Until global authentication exists, standalone development supplies the fixed test identity through a replaceable development configuration. The client should not own the application-wide settings.

## Screens and interaction

### Practice entry

- Show current learning language, interface locale, and CEFR level from global context.
- Show daily unique-word allowance used/remaining.
- Allow optional session filters by tags and parts of speech. Empty selections mean no filters.
- Explain when the allowance is exhausted or no content matches the filters.

### Card practice

- Present the learning-language word and a text field for the translation in the current interface locale.
- Submit answer to the backend and render the API's assessment: green exact, yellow near, red incorrect.
- Display the canonical answer supplied by the backend.
- After assessment, provide a difficulty rating from 1 (easy) to 5 (very difficult); do not infer this rating from correctness.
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

- A learner can start/resume a session, select optional filters, submit an answer, view assessment, rate difficulty, and proceed.
- UI renders the backend's exact/near/incorrect result without attempting its own comparison.
- Session filtering, batch size, remaining quota, and resumption reflect backend state.
- History renders day/week/month summaries and handles empty/loading/error states.
- UI is usable by keyboard and communicates assessment without color alone.
- Frontend can be built and served independently from the backend image, configured with the API base URL at deployment time.
