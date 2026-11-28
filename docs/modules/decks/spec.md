# Decks — module specification

**Status:** `DRAFT`

## Purpose and terminology

`Decks` is the agreed name of this module and its top-level domain model. This name does not prescribe a database table name or ORM mapping.

The module supports typed-recall vocabulary practice. Keep these concepts distinct:

- **Learning language:** the language of the word being learned; selected globally by the application.
- **Interface locale:** the global UI locale; it selects the language of the translation prompt and may change independently of the learning language.
- **CEFR level:** globally selected level A1–C2. A1 is the initial dataset/setting.
- **Daily batch:** the learner's daily allowance of unique words for one learning language.
- **Session:** one practice run using optional filters. A learner may start multiple sessions within the same daily batch.

## User-visible behavior

1. The client requests practice using the authenticated or temporary user identity and global learning-language, interface-locale, and CEFR context. Authentication itself is outside this module.
2. The learner may choose zero or more filters for the session: tags and/or parts of speech. With no filters, eligible words are drawn from the full available set for the learning language and level.
3. The module selects words for practice, mixing eligible content while giving higher priority to words with weaker prior progress.
4. A card presents a word in the learning language. The learner types its translation in the current interface locale and submits it.
5. The module compares the response and returns the assessment and canonical answer. The client displays green for exact, yellow for near, and red for incorrect.
6. After seeing the assessment, the learner rates recall difficulty from 1 (easy) to 5 (very difficult). Both that rating and answer correctness affect future review priority.
7. The learner can resume an unfinished session and inspect progress for a day, a week, or a month.

## Answer comparison

- Comparison is case-insensitive. Other characters remain significant, including spaces, commas, punctuation, and diacritics. Do not trim or remove characters before comparing.
- Use Unicode case folding for case-insensitive comparison.
- An exact match after case folding is **green**.
- For a non-exact answer, calculate character error percentage as `100 × LevenshteinDistance / max(answerLength, expectedLength)`. Compare against the configurable administrator threshold. The proposed initial threshold is **20%**.
- A non-exact answer at or below the threshold is **yellow**. An answer above the threshold is **red**. Empty or missing answers are red unless they exactly match an allowed empty answer (content validation should prevent empty canonical answers).
- For multiple accepted answer strings, choose the smallest error percentage; exact match to any accepted answer is green.
- The threshold is module configuration stored in PostgreSQL and can be changed by an administrator through database operations for the initial release. It is not user-configurable. The API owns the comparison result; the client only renders it.
- Store accepted answers as separate strings. If the intended answer contains multiple translations, punctuation within that string is significant. For example, `держать, занимать` matches `ДЕРЖАТЬ, ЗАНИМАТЬ`, while `держать занимать` does not.

## Daily batch and sessions

- Daily allowance is scoped to `(user, learning language, application-local calendar date)`; CEFR level and interface locale do not create a second allowance.
- Batch size is an administrator-controlled module setting stored in PostgreSQL. It caps the number of **unique words first presented** to that user for that learning language on that date.
- A daily batch is persistent. The learner can resume it after leaving the app. Multiple sessions and different filters may be used within the remaining allowance.
- A word already presented in a user's daily batch is not presented again in another session on that date.
- Filters are optional, chosen per session, and default to none. A session's filters constrain its selection from the words still available in the daily allowance.
- Capture the CEFR level when the daily batch is created and use that level for the remainder of the batch, even if the global level changes.
- Interface locale may change globally. Store the locale used for a session/answer so the displayed prompt and assessed answer can be understood in history; it does not change the daily allowance or progress identity.
- If filters leave no eligible words, report that no matching words are available; do not silently broaden the filters.

## Progress and prioritization

- Persist each presented word, submitted answer, assessment, correct answer reference, difficulty rating, user, learning language, CEFR snapshot, interface locale, session, and timestamps.
- Progress is separated by user, learning language, and CEFR level. Interface locale is recorded for context but does not split vocabulary mastery.
- Word selection prioritizes weaker progress and includes a mixed/random component among eligible words. Correctness and difficulty rating both influence future priority.
- Do not present the same word twice within one user's daily batch.
- Provide history summaries over the last day, week, and month, derived from attempt records.
- The precise scheduling/weighting formula is not yet selected and remains an open design decision before implementation.

## Vocabulary content

Each eligible vocabulary item needs a learning-language word, one or more accepted translation strings associated with an interface locale, CEFR level, part of speech, and zero or more tags. Content must support multiple learning languages and interface locales even though initial data may contain only one pair and A1.

## Boundaries and dependencies

- Decks owns vocabulary practice sessions, daily batches, answer evaluations, learning progress, and module configuration.
- The application owns authentication and global user settings. The module receives user identity, learning language, interface locale, and CEFR level as request context; it does not implement those global capabilities.
- The web client and future clients use the same versioned backend API. Clients do not connect to PostgreSQL directly or implement answer comparison/scheduling rules.
- The module emits structured logs through the application's shared logging abstraction. Destinations (for example stdout, disk, or Elasticsearch) belong to shared application configuration.

## Proposed API surface

Exact paths and wire schemas are implementation details to settle during backend design. The versioned API should provide operations equivalent to:

- Get daily batch status and remaining unique-word allowance.
- Create/list/resume a session with optional tag and part-of-speech filters.
- Get the next card in a session.
- Submit an answer and receive the canonical answer plus green/yellow/red assessment.
- Submit a 1–5 difficulty rating for the assessed card.
- Retrieve progress history for day, week, and month.

Define request/response schemas in OpenAPI so other clients can use the same contract.

## Failure and edge behavior

- Missing global context, invalid CEFR value, malformed filters, invalid rating, or invalid session/card state return a clear API validation/conflict error without advancing practice state.
- A repeated answer submission must not create duplicate attempts; use an idempotency key or enforce a single submission per card presentation.
- Rating is accepted only for a card whose answer was assessed. Repeating the same rating request must not create duplicate progress events.
- If the daily allowance is exhausted, report it explicitly. If no eligible vocabulary exists, report that separately from an exhausted allowance.
- If database or service errors prevent saving an answer/rating, do not report the action as saved; the client should retain the pending input and allow retry.

## Acceptance criteria

- [ ] User, learning language, interface locale, and CEFR context remain distinct in the API/domain model.
- [ ] A user can practice across multiple sessions while sharing one daily unique-word allowance per learning language.
- [ ] Session filters default to none and restrict only that session's word selection.
- [ ] Previously presented words are excluded from later sessions in that user's daily batch.
- [ ] A batch retains its initial CEFR level and can be resumed.
- [ ] Exact case-insensitive comparison ignores no characters other than case; the stated comma example passes and the missing-comma example fails exact comparison.
- [ ] Near-answer threshold is configurable in the database and exact, near, and incorrect results are distinguishable in the API.
- [ ] Each answer assessment and 1–5 difficulty rating is persisted and affects subsequent priority.
- [ ] History is available for day, week, and month.
- [ ] Vocabulary supports learning language, interface-locale translations, CEFR level, parts of speech, and tags.
- [ ] The web frontend uses the backend API; it does not own persisted learning rules.

## Open decisions

- Select the exact scheduling/weighting formula for combining answer correctness and difficulty rating.
- Confirm application-local timezone/date-boundary source for the daily allowance.
- Finalize API paths, schemas, and error codes during implementation planning.
