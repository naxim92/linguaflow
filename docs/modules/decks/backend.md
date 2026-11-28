# Decks — backend design

**Status:** `DRAFT`

## Responsibility

The backend is the source of truth for vocabulary, daily allowance, session/card state, answer evaluation, progress, prioritization, and history. It exposes a versioned HTTP API for the web frontend and future clients. The proposed framework is Python with FastAPI; PostgreSQL is the database.

Authentication is not part of Decks. A user identity is supplied by the hosting application. Until shared authentication exists, standalone development uses one fixed test identity through a replaceable development adapter. Do not make user ownership nullable in persisted progress.

## Domain model

Use `Decks` as the agreed top-level domain model/module name. The storage model should represent at least:

- Vocabulary item: learning language, word, CEFR level, part of speech, tags, active/content state.
- Locale-specific accepted translation strings for each vocabulary item.
- Module settings: daily unique-word limit and near-answer error threshold.
- Daily batch: user, learning language, local date, CEFR snapshot, generated quota, and progress state.
- Session: batch, selected filters, interface-locale snapshot, status, and timestamps.
- Card presentation: session/batch, vocabulary item, order, presentation state, and timestamps; unique per user/batch/vocabulary item.
- Answer assessment: submitted text, result, distance/error percentage, selected accepted answer, and timestamp.
- Difficulty rating: integer 1–5 linked to the assessment/presentation.

Keep attempt history append-oriented. Derive day/week/month aggregates from attempts initially. Do not use interface locale as part of the learning-progress identity; do retain it on session/attempt records for context.

## API responsibilities

Provide equivalent versioned operations for:

1. Reading daily-batch status and remaining quota.
2. Creating and resuming sessions with optional tag/part-of-speech filters.
3. Retrieving the next card.
4. Submitting an answer and returning the assessment and canonical answer.
5. Recording the difficulty rating after assessment.
6. Reading day, week, and month progress history.

OpenAPI schemas are the client contract. Validate context and all input server-side. The server computes answer comparison and word priority; do not trust client-provided correctness or progress.

## State and transaction requirements

- Creating/presenting a card must atomically reserve a unique vocabulary item against the daily allowance, avoiding duplicate assignment across concurrent sessions for the same user and language.
- Enforce uniqueness for `(user, learning language, local date, vocabulary item)` in the daily batch.
- Persist the CEFR and interface-locale snapshots used for the batch/session so a later global setting change cannot rewrite existing practice.
- Persist answer evaluation and card state transactionally. Make answer and rating writes idempotent so retries do not duplicate attempts/events.
- When no matching item remains under the selected filters, return a distinct no-eligible-content result. Do not broaden filters implicitly.
- Define daily local date using the application's global timezone context; this source remains to be confirmed.

## Answer evaluation

1. Validate non-empty canonical accepted answers in content data.
2. Apply Unicode case folding to submitted and accepted strings. Do not trim, collapse whitespace, remove punctuation, or strip diacritics.
3. Return exact/green if any accepted string matches exactly after case folding.
4. Otherwise calculate Levenshtein error percentage against each accepted answer as `100 × distance / max(lengths)`, then use the minimum percentage.
5. Return near/yellow when the minimum is at or below the database-configured threshold (initial proposal: 20%); otherwise return incorrect/red.

Store the threshold in module configuration. The initial release may change it via controlled database operation; no admin UI is in scope. Keep the algorithm behind a replaceable service/policy boundary so later policy changes do not require changing API consumers.

## Selection and progress

Selection uses the current learning language, batch's CEFR snapshot, and session filters, excludes all vocabulary already presented in that daily batch, then combines progress-based priority with a mixed/random component. Correctness and difficulty rating both affect future priority. The exact formula must be settled before implementation and should be isolated from session/API code.

The daily batch limit is an administrator-controlled count of unique words first presented. It applies across sessions for the same user, learning language, and local date. Interface locale and CEFR do not create additional quota.

## Migrations, seed data, and deployment

- Use Liquibase for versioned, atomic, reproducible PostgreSQL schema changes.
- Keep deterministic test vocabulary and test settings in a separate repeatable seed script or changelog context, clearly separated from production content.
- Build a backend Docker image with runtime dependencies. Keep database credentials and settings external to the image.
- Provide health/readiness behavior that distinguishes service availability from database readiness.
- Expose structured logs through the shared application logging abstraction. The module must not couple its domain services to a particular sink; shared configuration may route logs to stdout, disk, Elasticsearch, or multiple destinations.

## Observability and security boundaries

Log operational events with request/session correlation and module context. Avoid logging raw user answers by default; they can contain personal content and are not needed for ordinary diagnostics. Treat user ID as an external trusted identity claim provided by the application boundary, and scope every progress query/mutation by it.

## Backend acceptance checks

- Batch/session/card/assessment/rating persistence obeys the uniqueness and transactional requirements above.
- Two clients cannot consume the same last quota slot or present the same word twice in one daily batch.
- Rule thresholds and batch size are read from persisted module configuration.
- API contract documents the context, schemas, idempotency, and error behavior needed by non-web clients.
- Test data can be loaded repeatedly into a clean database without changing schema migration history.
