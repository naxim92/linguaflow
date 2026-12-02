# Decks API test plan

**Status:** `READY FOR CLAUDE`

This plan defines observable acceptance criteria and contract scenarios for the Decks HTTP API. It is based on [`openapi.yaml`](./openapi.yaml), [`api.md`](./api.md), and [`spec.md`](./spec.md). It does not prescribe application internals. The repository has a FastAPI and test-infrastructure skeleton, but no Decks endpoint behavior yet. The OpenAPI contract checks are executable; HTTP, domain, and PostgreSQL scenarios remain specifications for implementation.

**Test-first requirement:** For each behavior, write its executable test from these approved scenarios before implementing the corresponding application behavior. Do not satisfy planned tests with test-only stubs or weaken the acceptance criteria to fit an implementation.

## Running the current checks

The current executable tests validate the OpenAPI contract. From the repository root, create and activate a virtual environment, install `requirements-test.txt`, then run `python -m pytest` or `python -m pytest -m contract`. See the repository [README](../../../README.md) for the full commands. HTTP, domain, and PostgreSQL scenarios below are planned checks. The test database (`compose.test.yaml`), per-test rollback fixtures, and the controlled seed in `modules/decks/tests/fixtures/postgres/decks_test_seed.sql` are in place; see the README for setup and suite selection.

## Test layers

- **OpenAPI contract checks:** parse the OpenAPI 3.1 document, reject duplicate YAML keys, and validate representative request and response payloads against the referenced schemas.
- **HTTP API acceptance tests:** exercise the FastAPI app in-process through Starlette `TestClient` and verify status, media type, response shape, state transitions, and stable error codes.
- **Domain unit tests:** verify answer assessment, review-priority scores, calendar boundaries, and other deterministic rules without HTTP or PostgreSQL.
- **PostgreSQL integration tests:** verify transaction boundaries, uniqueness constraints, idempotency persistence, and concurrency behavior.

## Common test context

Use a deterministic test identity and context unless the scenario overrides them:

```text
X-User-Id: test-user-1
X-Learning-Language: ru
X-Interface-Locale: en-US
X-CEFR-Level: B1
X-Device-Timezone: Europe/Moscow
X-Local-Date: 2026-12-01
```

The client reads the device's regional timezone settings and sends the corresponding IANA timezone and local date in `X-Device-Timezone` and `X-Local-Date`. Use a controllable clock in tests so the date can be fixed deterministically.

Use a controlled fixture with:

- a configured daily quota;
- vocabulary records spanning at least two tags, two parts of speech, and multiple accepted answers;
- non-empty canonical answers;
- a configurable near-answer threshold;
- a controllable clock and random source for deterministic boundary and weighted-selection tests.

## API acceptance criteria

| ID | Requirement | Verification layer |
|---|---|---|
| API-01 | Responses conform to the documented status, media type, required fields, enums, and nullability. | Contract + HTTP |
| API-02 | Every operation is scoped to trusted user and learning-language context; a resource outside the caller's scope is not disclosed. | HTTP + PostgreSQL |
| API-03 | Reading daily status does not create a batch; an absent batch reports zero used and the configured quota remaining. | HTTP + PostgreSQL |
| API-04 | Session filters support both `tags` and `parts_of_speech`, are optional, and default to no filtering. | Contract + HTTP |
| API-05 | A daily batch is unique per user, learning language, and host-local date; CEFR is snapshotted on the batch and locale on each session. | PostgreSQL |
| API-06 | Card reservation honors session filters, the batch CEFR snapshot, the shared daily quota, and no-repeat-per-batch behavior. | HTTP + PostgreSQL |
| API-07 | Terminal card outcomes are distinct successful `200` variants: `session_complete`, `daily_limit_reached`, and `no_matching_words`. Filters are never broadened implicitly. | Contract + HTTP |
| API-08 | Answers are assessed server-side using Unicode case folding only and the configured Levenshtein percentage threshold. Empty submitted strings are accepted and assess as incorrect; canonical answers are non-empty. | Unit + HTTP |
| API-09 | Answer writes atomically persist one assessment per card. Exact key/request replay returns the stored result; key reuse with a different card or payload conflicts; a new key for an already assessed card conflicts. | HTTP + PostgreSQL |
| API-10 | Ratings are accepted only after assessment, are integers from 1 to 5, and cannot be changed after the first accepted rating. Repeating the same rating is idempotent. | HTTP + PostgreSQL |
| API-11 | Progress uses day, ISO-week, and month boundaries in the supplied device timezone and local date; `exact` and `near` count as successful attempts. Empty denominators produce `null` rates. | Unit + HTTP |
| API-12 | Invalid context or filters use `400`; invalid body/domain values use `422`; state conflicts use `409`; dependency failures use `503`. Errors use `application/problem+json` and the documented `Problem` fields. | Contract + HTTP |
| API-13 | Review priority uses the deterministic score and weighted random draw defined in `spec.md`; previous progress is scoped by user, learning language, and CEFR, not interface locale. | Unit + PostgreSQL |

## Contract scenarios

| ID | Setup and request | Expected result | Layer |
|---|---|---|---|
| CT-01 | Parse the OpenAPI file with duplicate-key detection and inspect session/filter routes. | Parsing succeeds with no duplicate keys; `createSession` is `POST /sessions`, and `/filters` exposes only `GET`. | Contract |
| CT-02 | Validate a `CreateSessionRequest` containing `filters.tags` and `filters.parts_of_speech`. | Both properties are accepted; unknown filter properties are rejected by the schema. | Contract |
| CT-03 | `GET /daily-batch` when no batch exists. | `200`; `batch_id` and `cefr_level` are `null`; `presented_count` is `0`; remaining quota equals the configured limit. A second GET still does not create a batch. | HTTP + PostgreSQL |
| CT-04 | `GET /filters` with a valid context. | `200`; response contains unique `tags` and `parts_of_speech` arrays for the active language/CEFR context. | HTTP |
| CT-05 | `POST /sessions` with no body filters. | `201`; session has empty/default filters and a valid session schema. | HTTP + PostgreSQL |
| CT-06 | `POST /sessions` with a tag and a part of speech. | `201`; saved session reflects both filters; later cards satisfy both. | HTTP + PostgreSQL |
| CT-07 | `POST /sessions` twice for the same user, learning language, and local day. | Both sessions share the same daily batch and unique-word quota. | PostgreSQL |
| CT-08 | `GET /sessions?status=active`. | `200`; only today's sessions with status `active` are returned. | HTTP |
| CT-09 | `GET /sessions?status=unknown`. | `400` Problem Details with code `INVALID_FILTER`. | HTTP |
| CT-10 | Request next card with eligible matching content and available quota. | `200`, `kind=card`; card matches filters and batch CEFR; quota reflects the reservation. | HTTP + PostgreSQL |
| CT-11 | Request next card when filters match no unpresented content. | `200`, `kind=no_matching_words`; filters remain unchanged and no card is reserved. | HTTP + PostgreSQL |
| CT-12 | Request next card after daily quota is consumed. | `200`, `kind=daily_limit_reached`; no additional word is reserved. | HTTP + PostgreSQL |
| CT-13 | Request next card for a completed session. | `200`, `kind=session_complete`. | HTTP |
| CT-14 | Two sessions concurrently reserve the final quota slot or the same candidate word. | At most one reservation succeeds for that word/slot; quota is not exceeded and no duplicate word exists in the batch. | PostgreSQL concurrency |
| CT-15 | Submit an answer differing from an accepted answer only by Unicode case. | `200`; `outcome=exact`, `color=green`, and canonical answer is returned. | Unit + HTTP |
| CT-16 | Submit non-exact answers just below, exactly at, and just above the configured threshold. | Below and at threshold are `near`; above is `incorrect`; returned percentage and threshold agree with calculation. | Unit + HTTP |
| CT-17 | Submit answers with different whitespace, punctuation, or diacritics. | Those characters are significant; no trimming or normalization occurs before comparison. | Unit + HTTP |
| CT-18 | Submit an empty string for a card with non-empty accepted answers. | Request is accepted and assessed as `incorrect`/red; no trimming or missing-field error occurs. | HTTP |
| CT-19 | Submit an answer, record its rating, advance to another card, then replay the identical answer request with the same idempotency key. | `200`; the original assessment is returned, even though the card is no longer awaiting an answer; only one attempt exists. | HTTP + PostgreSQL |
| CT-20 | Reuse an idempotency key with a different answer payload or a different card ID. | `409` Problem Details with code `IDEMPOTENCY_KEY_REUSED`; original assessment remains unchanged. | HTTP + PostgreSQL |
| CT-20a | Submit a second answer for an assessed card with a new idempotency key. | `409` Problem Details with code `CARD_ALREADY_ASSESSED`; no second attempt is created. | HTTP + PostgreSQL |
| CT-21 | Submit a rating before the card has an assessment. | `409`; no rating or progress event is saved. | HTTP + PostgreSQL |
| CT-22 | Submit rating values `0` and `6`. | `422`; rating remains unchanged. | Contract + HTTP |
| CT-23 | Repeat the saved rating, then try a different value. | Same value returns `200` without duplication; different value returns `409` with code `RATING_ALREADY_RECORDED`. | HTTP + PostgreSQL |
| CT-24 | Request progress for each supported period with attempts in and outside the window. | `200`; boundaries are explicit UTC instants derived from the supplied device timezone and local date; only in-window attempts contribute. | Unit + HTTP |
| CT-25 | Request progress with no assessments and with assessments but no ratings. | Counts are zero as applicable; `success_rate` and `mean_difficulty` are `null` when denominators are absent. | HTTP |
| CT-26 | Change global CEFR or interface locale after a batch/session is created, then resume. | Existing batch retains its CEFR snapshot; existing session retains its locale snapshot. | HTTP + PostgreSQL |
| CT-27 | Make persistence unavailable during answer or rating write. | `503` Problem Details; no partial state change is visible and the response does not claim the write was saved. | HTTP + PostgreSQL |
| CT-28 | Request another user's session/card using the current user's trusted context. | `404` in the caller's scope; resource details are not disclosed. | HTTP + PostgreSQL |

## Domain unit cases

### Answer assessment

- Exact match after Unicode case folding returns `exact` with zero distance and zero error percentage.
- Punctuation, whitespace, and diacritics remain significant.
- Multiple accepted answers use the lowest error percentage; any exact match wins.
- Error percentage is `100 * distance / max(lengths)`; the configured threshold is inclusive for `near`.
- Empty submission against a non-empty canonical answer returns `incorrect`; empty canonical content is rejected by content validation.

### Review priority

For an assessed word, map outcome to `error_score`: `exact=0`, `near=0.5`, `incorrect=1`. Map rating to `(rating - 1) / 4`, using `0.5` when there is no rating. A word with no assessment has neutral `priority_score=0.5`. Calculate:

```text
priority_score = 0.7 * error_score + 0.3 * difficulty_score
selection_weight = 1 + 9 * priority_score
```

Unit cases verify the exact scores and weights, including lower weight for an exact/easy item than an incorrect/difficult item. Weighted selection tests inject a deterministic random source; API tests assert eligibility, uniqueness, and quota invariants rather than a particular random sequence.

## Decisions captured by this plan

- The client supplies its device IANA timezone in `X-Device-Timezone` and corresponding local date in `X-Local-Date`; both are persisted on the daily batch.
- An unsupported `status` query value is a malformed filter and returns `400 INVALID_FILTER`.
- Empty submitted answers are accepted and assess as incorrect; accepted canonical answers must be non-empty.
- The review-priority formula and weighted-selection rule are defined in `spec.md` and `decisions.md`.
- The route map, normal `next-card` outcomes, and answer idempotency semantics are defined in `api.md`, `openapi.yaml`, and `decisions.md`.
