# Decks HTTP API

**Status:** `READY FOR REVIEW`

The normative wire contract is [`openapi.yaml`](./openapi.yaml). This note explains its domain mapping, request context, state transitions, and implementation constraints. It is based on the Decks module requirements; the application repository currently has no service code or established API conventions.

## Design choices

- OpenAPI 3.1 in YAML is the contract source. It is readable in review, supports JSON Schema 2020-12, and can drive server/client generation and contract checks later without choosing a runtime now.
- All routes are under `/api/v1/decks`. Breaking wire changes require a new major API version.
- The hosting application supplies trusted learner context in headers. `X-User-Id` must be injected from authenticated application identity by a trusted gateway or middleware; clients must not be allowed to choose another user's identity. Authentication and authorization remain outside Decks.
- Learning language, interface locale, CEFR level, and application timezone are separate context values. Language tags use BCP 47; CEFR is one of `A1`–`C2`; timezone is an IANA timezone identifier. The application timezone is used for daily batch boundaries and calendar history windows. The host must configure its source before implementation.
- A missing batch is represented as an empty current-day status by `GET /daily-batch`; this read does not create state. The first `POST /sessions` creates or reuses the unique daily batch atomically.
- Selecting the next card is a state-changing operation because it reserves a unique word against the daily quota. It uses `POST`, and clients must not automatically retry it unless they know whether the response was received. If the response is lost, fetch the session to inspect its current card before requesting another.
- Answer submissions require `Idempotency-Key`. Replays with the same key and payload return the stored result; the same key with a different payload returns `409 IDEMPOTENCY_KEY_REUSED`. Enforce one assessment per card and retain its idempotency record for at least as long as the attempt. Rating uses `PUT`, keyed by card, and is idempotent for the same value; a different value after the first accepted rating returns `409 RATING_ALREADY_RECORDED`.
- “Day”, “week”, and “month” history mean the current calendar day, ISO week (Monday through Sunday), and calendar month in the supplied application timezone. The response includes explicit UTC boundaries. This makes the UI window unambiguous.

## Endpoint map

| Operation | Route | Purpose |
|---|---|---|
| Read today's allowance | `GET /daily-batch` | Return used and remaining unique-word quota, including an empty status if no batch exists yet. |
| Read available filters | `GET /filters` | Return tags and parts of speech available for the current language/CEFR snapshot. |
| Create a practice session | `POST /sessions` | Start a session with optional tag and part-of-speech filters; create/reuse today's batch. |
| List/resume sessions | `GET /sessions`, `GET /sessions/{sessionId}` | List today's sessions and retrieve one session, including its currently assigned card when present. |
| Reserve next card | `POST /sessions/{sessionId}/next-card` | Assign the next eligible word or return why no card is available. |
| Assess answer | `POST /cards/{cardId}/answer` | Persist learner text and return server-computed classification and canonical answer. |
| Record difficulty | `PUT /cards/{cardId}/rating` | Record the 1–5 recall difficulty after assessment. |
| Read progress | `GET /progress?period=day\|week\|month` | Return aggregate attempt counts, outcome rates, and mean recorded difficulty. |

## State and transaction rules

1. Session creation and daily-batch creation/reuse must be atomic for `(user_id, learning_language, local_date)`. CEFR is snapshotted on the batch; interface locale is snapshotted on the session.
2. Reserving a card must atomically select an eligible word, exclude words already presented anywhere in the user's daily batch, and enforce the quota. The database must enforce uniqueness for `(user_id, learning_language, batch_date, vocabulary_item_id)` so concurrent sessions cannot duplicate a word.
3. `POST .../next-card` returns `200` with a `NextCardResult`. `kind=card` includes the card. `kind=session_complete`, `kind=daily_limit_reached`, and `kind=no_matching_words` are normal terminal outcomes and are distinct. The previous card must be rated before advancing. A filter that has no eligible words is never broadened implicitly.
4. Answer persistence and assessment are one transaction. The assessment uses Unicode case folding only, then Levenshtein character distance; it does not trim or normalize punctuation, whitespace, or diacritics. It returns `exact`, `near`, or `incorrect` plus display color `green`, `yellow`, or `red`. For non-exact matches, percentage is `100 * distance / max(lengths)` and the configured threshold is inclusive for `near`.
5. `canonical_answer` is the accepted answer with the smallest error percentage (and an exact match when exact). Return that one answer, not every accepted translation.
6. A rating can be recorded only after answer assessment. Invalid state, validation errors, or failed persistence must not advance practice state. Every read or mutation is scoped by trusted user identity and learning language.
7. Progress counts are derived from persisted assessments. `successful_attempts` includes both `exact` and `near`; a missing denominator produces `success_rate: null`, not zero. Mean difficulty is null when no rating exists.

## Error contract

Errors use RFC 9457 Problem Details (`application/problem+json`) with stable Decks `code`, optional field-level `errors`, and a `request_id` for log correlation. Clients branch on HTTP status and `code`, not on human-readable `detail` text.

| HTTP | Example codes | Meaning |
|---|---|---|
| `400` | `INVALID_CONTEXT`, `INVALID_FILTER` | Context header is malformed or filter syntax is invalid. |
| `401` / `403` | `UNAUTHENTICATED` / `FORBIDDEN` | Hosting application authentication/authorization failure. |
| `404` | `SESSION_NOT_FOUND`, `CARD_NOT_FOUND` | Resource does not exist in the caller's scope. |
| `409` | `SESSION_NOT_ACTIVE`, `CARD_NOT_RATED`, `CARD_NOT_ASSESSED`, `IDEMPOTENCY_KEY_REUSED`, `RATING_ALREADY_RECORDED` | Current state prevents the requested transition or an idempotency key conflicts. |
| `422` | `VALIDATION_ERROR` | A field failed schema or domain validation. |
| `503` | `DEPENDENCY_UNAVAILABLE` | Persistence or required service is unavailable; write is not acknowledged as saved. |

Daily quota exhaustion and no matching content are successful `NextCardResult` outcomes, not errors. Server errors must not expose SQL, stack traces, accepted answers for unrelated cards, or raw stored user data.

## Implementation handoff notes

- Keep this API independent of a particular server framework. The proposed FastAPI stack in module planning may generate/serve the contract, but must not redefine it implicitly.
- Persist assessment inputs/results, threshold used, selected canonical answer, timestamps, and rating so results remain explainable after settings change.
- Keep answer evaluation and review-priority calculations in domain services; clients submit only answer text and rating, never correctness, error percentage, quota, or priority.
- Add database constraints and transaction/concurrency checks for daily uniqueness, quota reservation, answer idempotency, and single rating. OpenAPI alone cannot guarantee these invariants.
- Current design packet has unresolved product/operational choices: exact review-priority formula (a separate formula proposal is marked ready for review) and the authoritative source for application timezone. They should be approved before implementation. They do not change the wire shape described here, but the host timezone source must be configured consistently.

## Review checklist

- [ ] Confirm the request-context headers match the hosting application's context propagation.
- [ ] Confirm IANA timezone is available to the module on every request and is the calendar boundary source.
- [ ] Approve the route and naming conventions.
- [ ] Approve terminal `NextCardResult` outcomes as `200` response variants.
- [ ] Approve idempotency behavior, especially replay and rating conflict semantics.
- [ ] Resolve the scheduling formula and link its approved version to the backend design.

