"""Decks operations over PostgreSQL (psycopg 3, plain SQL; D-025).

Each operation runs inside ``connection.transaction()``: a transaction in
production, a savepoint inside the per-test transaction. Domain errors are
raised inside that block so nothing they interrupt is persisted. Every read
and mutation is scoped by the trusted user ID and learning language.

Timestamps of presentations, assessments, ratings and sessions come from the
injected clock (D-029).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

import psycopg
from psycopg import errors as pg_errors
from psycopg.rows import dict_row

from decks_api.context import RequestContext
from decks_api.domain.assessment import AcceptedAnswer, assess_answer
from decks_api.domain.periods import period_bounds
from decks_api.domain.priority import LatestResult, choose_weighted
from decks_api.problems import (
    DecksError,
    FieldError,
    card_not_found,
    conflict,
    session_not_found,
    validation_error,
)
from decks_api.schemas import SessionFilters

Clock = Callable[[], datetime]
Row = dict[str, Any]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _timestamp(value: datetime) -> str:
    return value.astimezone(UTC).isoformat()


def _parse_uuid(value: str) -> UUID | None:
    try:
        return UUID(value)
    except ValueError:
        return None


def _one(connection: psycopg.Connection, query: str, params: Any = None) -> Row | None:
    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(query, params)
        return cursor.fetchone()


def _all(connection: psycopg.Connection, query: str, params: Any = None) -> list[Row]:
    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(query, params)
        return cursor.fetchall()


@dataclass(frozen=True)
class ModuleSettings:
    daily_word_limit: int
    near_threshold_percent: Decimal


def _settings(connection: psycopg.Connection) -> ModuleSettings:
    row = _one(
        connection,
        "SELECT daily_word_limit, near_threshold_percent FROM decks.decks_settings WHERE id = 1",
    )
    if row is None:
        raise RuntimeError("Decks module settings (decks.decks_settings) are not loaded")
    return ModuleSettings(row["daily_word_limit"], row["near_threshold_percent"])


def _today_batch(connection: psycopg.Connection, ctx: RequestContext) -> Row | None:
    return _one(
        connection,
        """
        SELECT id, local_date, timezone, learning_language, cefr_level, word_limit_snapshot
        FROM decks.daily_batch
        WHERE user_id = %s AND learning_language = %s AND local_date = %s
        """,
        (ctx.user_id, ctx.learning_language, ctx.local_date),
    )


def _presented_in_batch(connection: psycopg.Connection, batch_id: UUID) -> int:
    row = _one(connection, "SELECT count(*) AS n FROM decks.card_presentation WHERE daily_batch_id = %s", (batch_id,))
    assert row is not None
    return row["n"]


def _quota(limit: int, presented: int) -> dict[str, int]:
    return {"limit": limit, "presented": presented, "remaining": max(limit - presented, 0)}


# ---------------------------------------------------------------------------
# Daily batch and filters
# ---------------------------------------------------------------------------


def get_daily_batch(connection: psycopg.Connection, ctx: RequestContext) -> dict[str, Any]:
    """Read-only status of today's batch; an absent batch reports the configured quota."""
    with connection.transaction():
        batch = _today_batch(connection, ctx)
        if batch is None:
            limit = _settings(connection).daily_word_limit
            return {
                "batch_id": None,
                "batch_date": ctx.local_date.isoformat(),
                "timezone": ctx.timezone,
                "learning_language": ctx.learning_language,
                "cefr_level": None,
                "quota_limit": limit,
                "presented_count": 0,
                "remaining_count": limit,
            }
        presented = _presented_in_batch(connection, batch["id"])
        quota = _quota(batch["word_limit_snapshot"], presented)
        return {
            "batch_id": str(batch["id"]),
            "batch_date": batch["local_date"].isoformat(),
            "timezone": batch["timezone"],
            "learning_language": batch["learning_language"],
            "cefr_level": batch["cefr_level"],
            "quota_limit": quota["limit"],
            "presented_count": quota["presented"],
            "remaining_count": quota["remaining"],
        }


def get_available_filters(connection: psycopg.Connection, ctx: RequestContext) -> dict[str, Any]:
    """Tag keys (D-027) and parts of speech of active content for the context.

    Uses today's batch CEFR snapshot when a batch exists, otherwise the
    current CEFR header. Only items with an accepted answer in the interface
    locale are practicable, so only those contribute values.
    """
    with connection.transaction():
        batch = _today_batch(connection, ctx)
        cefr_level = batch["cefr_level"] if batch is not None else ctx.cefr_level
        params = {"language": ctx.learning_language, "cefr": cefr_level, "locale": ctx.interface_locale}
        eligible = """
            SELECT vi.id, vi.part_of_speech
            FROM decks.vocabulary_item vi
            WHERE vi.learning_language = %(language)s
              AND vi.cefr_level = %(cefr)s
              AND vi.is_active
              AND EXISTS (
                  SELECT 1 FROM decks.accepted_answer aa
                  WHERE aa.vocabulary_item_id = vi.id AND aa.interface_locale = %(locale)s
              )
        """
        parts = _all(
            connection,
            f"SELECT DISTINCT part_of_speech FROM ({eligible}) AS e ORDER BY part_of_speech",
            params,
        )
        tags = _all(
            connection,
            f"""
            SELECT DISTINCT t.tag_key
            FROM ({eligible}) AS e
            JOIN decks.vocabulary_item_tag vit ON vit.vocabulary_item_id = e.id
            JOIN decks.vocabulary_tag t ON t.id = vit.tag_id
            ORDER BY t.tag_key
            """,
            params,
        )
        return {
            "tags": [row["tag_key"] for row in tags],
            "parts_of_speech": [row["part_of_speech"] for row in parts],
        }


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------

_SESSION_COLUMNS = """
    s.id, s.daily_batch_id, s.interface_locale, s.status, s.created_at, s.updated_at,
    b.learning_language, b.cefr_level, b.word_limit_snapshot
"""


def _session_filters(connection: psycopg.Connection, session_id: UUID) -> dict[str, list[str]]:
    tags = _all(
        connection,
        """
        SELECT t.tag_key FROM decks.session_tag_filter f
        JOIN decks.vocabulary_tag t ON t.id = f.tag_id
        WHERE f.session_id = %s ORDER BY t.tag_key
        """,
        (session_id,),
    )
    parts = _all(
        connection,
        "SELECT part_of_speech FROM decks.session_pos_filter WHERE session_id = %s ORDER BY part_of_speech",
        (session_id,),
    )
    return {"tags": [row["tag_key"] for row in tags], "parts_of_speech": [row["part_of_speech"] for row in parts]}


def _session_presented(connection: psycopg.Connection, session_id: UUID) -> int:
    row = _one(connection, "SELECT count(*) AS n FROM decks.card_presentation WHERE session_id = %s", (session_id,))
    assert row is not None
    return row["n"]


def _summary(connection: psycopg.Connection, session: Row) -> dict[str, Any]:
    return {
        "id": str(session["id"]),
        "status": session["status"],
        "learning_language": session["learning_language"],
        "interface_locale": session["interface_locale"],
        "cefr_level": session["cefr_level"],
        "filters": _session_filters(connection, session["id"]),
        "created_at": _timestamp(session["created_at"]),
        "presented_count": _session_presented(connection, session["id"]),
    }


def _session_detail(connection: psycopg.Connection, session: Row) -> dict[str, Any]:
    current = _current_card(connection, session["id"])
    return {
        **_summary(connection, session),
        "daily_batch_id": str(session["daily_batch_id"]),
        "updated_at": _timestamp(session["updated_at"]),
        "current_card": None if current is None or current["state"] == "rated" else _card(connection, current),
    }


def _find_session(
    connection: psycopg.Connection, ctx: RequestContext, session_id: str, *, lock_batch: bool = False
) -> Row:
    parsed = _parse_uuid(session_id)
    if parsed is None:
        raise session_not_found()
    lock = "FOR UPDATE OF b" if lock_batch else ""
    session = _one(
        connection,
        f"""
        SELECT {_SESSION_COLUMNS}
        FROM decks.practice_session s
        JOIN decks.daily_batch b ON b.id = s.daily_batch_id
        WHERE s.id = %s AND b.user_id = %s AND b.learning_language = %s
        {lock}
        """,
        (parsed, ctx.user_id, ctx.learning_language),
    )
    if session is None:
        raise session_not_found()
    return session


def _get_or_create_batch(connection: psycopg.Connection, ctx: RequestContext, now: datetime) -> UUID:
    batch = _today_batch(connection, ctx)
    if batch is not None:
        return batch["id"]
    limit = _settings(connection).daily_word_limit
    # Atomic create-or-reuse; an existing batch keeps its CEFR and limit snapshots.
    connection.execute(
        """
        INSERT INTO decks.daily_batch
            (user_id, learning_language, local_date, timezone, cefr_level, word_limit_snapshot, created_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (user_id, learning_language, local_date) DO NOTHING
        """,
        (ctx.user_id, ctx.learning_language, ctx.local_date, ctx.timezone, ctx.cefr_level, limit, now),
    )
    batch = _today_batch(connection, ctx)
    assert batch is not None
    return batch["id"]


def create_session(
    connection: psycopg.Connection, ctx: RequestContext, filters: SessionFilters | None, clock: Clock
) -> dict[str, Any]:
    """Create a session in today's batch, creating or reusing the batch atomically.

    Tag filters must name existing tag keys of the learning language (they
    are stored by tag ID); an unknown key is a ``422`` field error.
    """
    tag_keys = list(filters.tags or []) if filters else []
    parts_of_speech = list(filters.parts_of_speech or []) if filters else []
    now = clock()
    with connection.transaction():
        tag_ids: list[UUID] = []
        if tag_keys:
            rows = _all(
                connection,
                "SELECT id, tag_key FROM decks.vocabulary_tag WHERE learning_language = %s AND tag_key = ANY(%s)",
                (ctx.learning_language, tag_keys),
            )
            known = {row["tag_key"]: row["id"] for row in rows}
            unknown = [key for key in tag_keys if key not in known]
            if unknown:
                raise validation_error(
                    [
                        FieldError("filters.tags", "unknown_tag", f"Unknown tag key {key!r} for the learning language.")
                        for key in unknown
                    ]
                )
            tag_ids = [known[key] for key in tag_keys]

        batch_id = _get_or_create_batch(connection, ctx, now)
        row = _one(
            connection,
            """
            INSERT INTO decks.practice_session (daily_batch_id, interface_locale, status, created_at, updated_at)
            VALUES (%s, %s, 'active', %s, %s)
            RETURNING id
            """,
            (batch_id, ctx.interface_locale, now, now),
        )
        assert row is not None
        session_id = row["id"]
        for tag_id in tag_ids:
            connection.execute(
                "INSERT INTO decks.session_tag_filter (session_id, tag_id) VALUES (%s, %s)", (session_id, tag_id)
            )
        for part_of_speech in parts_of_speech:
            connection.execute(
                "INSERT INTO decks.session_pos_filter (session_id, part_of_speech) VALUES (%s, %s)",
                (session_id, part_of_speech),
            )
        return _session_detail(connection, _find_session(connection, ctx, str(session_id)))


def list_sessions(connection: psycopg.Connection, ctx: RequestContext, status: str | None) -> dict[str, Any]:
    """Today's sessions of the caller, newest first, optionally by status."""
    with connection.transaction():
        sessions = _all(
            connection,
            f"""
            SELECT {_SESSION_COLUMNS}
            FROM decks.practice_session s
            JOIN decks.daily_batch b ON b.id = s.daily_batch_id
            WHERE b.user_id = %s AND b.learning_language = %s AND b.local_date = %s
              AND (%s::text IS NULL OR s.status = %s::text)
            ORDER BY s.created_at DESC, s.id
            """,
            (ctx.user_id, ctx.learning_language, ctx.local_date, status, status),
        )
        return {"items": [_summary(connection, session) for session in sessions]}


def get_session(connection: psycopg.Connection, ctx: RequestContext, session_id: str) -> dict[str, Any]:
    with connection.transaction():
        return _session_detail(connection, _find_session(connection, ctx, session_id))


# ---------------------------------------------------------------------------
# Cards
# ---------------------------------------------------------------------------

_CARD_COLUMNS = """
    cp.id, cp.session_id, cp.daily_batch_id, cp.vocabulary_item_id, cp.ordinal, cp.presented_at,
    vi.lemma, vi.part_of_speech, b.learning_language, b.cefr_level, s.interface_locale, s.status AS session_status,
    aa.id AS assessment_id, dr.id AS rating_id,
    CASE WHEN dr.id IS NOT NULL THEN 'rated'
         WHEN aa.id IS NOT NULL THEN 'assessed'
         ELSE 'awaiting_answer' END AS state
"""

_CARD_FROM = """
    FROM decks.card_presentation cp
    JOIN decks.practice_session s ON s.id = cp.session_id
    JOIN decks.daily_batch b ON b.id = cp.daily_batch_id
    JOIN decks.vocabulary_item vi ON vi.id = cp.vocabulary_item_id
    LEFT JOIN decks.answer_assessment aa ON aa.card_presentation_id = cp.id
    LEFT JOIN decks.difficulty_rating dr ON dr.answer_assessment_id = aa.id
"""


def _current_card(connection: psycopg.Connection, session_id: UUID) -> Row | None:
    return _one(
        connection,
        f"SELECT {_CARD_COLUMNS} {_CARD_FROM} WHERE cp.session_id = %s ORDER BY cp.ordinal DESC LIMIT 1",
        (session_id,),
    )


def _card(connection: psycopg.Connection, card: Row) -> dict[str, Any]:
    tags = _all(
        connection,
        """
        SELECT t.tag_key FROM decks.vocabulary_item_tag vit
        JOIN decks.vocabulary_tag t ON t.id = vit.tag_id
        WHERE vit.vocabulary_item_id = %s ORDER BY t.tag_key
        """,
        (card["vocabulary_item_id"],),
    )
    return {
        "id": str(card["id"]),
        "session_id": str(card["session_id"]),
        "prompt": card["lemma"],
        "learning_language": card["learning_language"],
        "interface_locale": card["interface_locale"],
        "part_of_speech": card["part_of_speech"],
        "tags": [row["tag_key"] for row in tags],
        "state": card["state"],
        "presented_at": _timestamp(card["presented_at"]),
    }


def _find_card(connection: psycopg.Connection, ctx: RequestContext, card_id: str, *, lock: bool = False) -> Row:
    parsed = _parse_uuid(card_id)
    if parsed is None:
        raise card_not_found()
    lock_clause = "FOR UPDATE OF cp" if lock else ""
    card = _one(
        connection,
        f"""
        SELECT {_CARD_COLUMNS} {_CARD_FROM}
        WHERE cp.id = %s AND b.user_id = %s AND b.learning_language = %s
        {lock_clause}
        """,
        (parsed, ctx.user_id, ctx.learning_language),
    )
    if card is None:
        raise card_not_found()
    return card


def _eligible_items(connection: psycopg.Connection, session: Row) -> list[UUID]:
    rows = _all(
        connection,
        """
        SELECT vi.id
        FROM decks.vocabulary_item vi
        WHERE vi.learning_language = %(language)s
          AND vi.cefr_level = %(cefr)s
          AND vi.is_active
          AND NOT EXISTS (
              SELECT 1 FROM decks.card_presentation cp
              WHERE cp.daily_batch_id = %(batch)s AND cp.vocabulary_item_id = vi.id
          )
          AND EXISTS (
              SELECT 1 FROM decks.accepted_answer aa
              WHERE aa.vocabulary_item_id = vi.id AND aa.interface_locale = %(locale)s
          )
          AND (
              NOT EXISTS (SELECT 1 FROM decks.session_pos_filter f WHERE f.session_id = %(session)s)
              OR vi.part_of_speech IN (
                  SELECT f.part_of_speech FROM decks.session_pos_filter f WHERE f.session_id = %(session)s
              )
          )
          AND (
              NOT EXISTS (SELECT 1 FROM decks.session_tag_filter f WHERE f.session_id = %(session)s)
              OR EXISTS (
                  SELECT 1 FROM decks.vocabulary_item_tag vit
                  JOIN decks.session_tag_filter f ON f.tag_id = vit.tag_id
                  WHERE f.session_id = %(session)s AND vit.vocabulary_item_id = vi.id
              )
          )
        ORDER BY vi.id
        """,
        {
            "language": session["learning_language"],
            "cefr": session["cefr_level"],
            "batch": session["daily_batch_id"],
            "locale": session["interface_locale"],
            "session": session["id"],
        },
    )
    return [row["id"] for row in rows]


def _latest_results(
    connection: psycopg.Connection, ctx: RequestContext, session: Row, item_ids: list[UUID]
) -> dict[UUID, LatestResult]:
    """Latest assessment per word for the user, learning language and batch CEFR (any locale)."""
    rows = _all(
        connection,
        """
        SELECT DISTINCT ON (cp.vocabulary_item_id) cp.vocabulary_item_id, aa.outcome, dr.value AS rating
        FROM decks.answer_assessment aa
        JOIN decks.card_presentation cp ON cp.id = aa.card_presentation_id
        JOIN decks.daily_batch b ON b.id = cp.daily_batch_id
        LEFT JOIN decks.difficulty_rating dr ON dr.answer_assessment_id = aa.id
        WHERE b.user_id = %s AND b.learning_language = %s AND b.cefr_level = %s
          AND cp.vocabulary_item_id = ANY(%s)
        ORDER BY cp.vocabulary_item_id, aa.assessed_at DESC, aa.id DESC
        """,
        (ctx.user_id, session["learning_language"], session["cefr_level"], item_ids),
    )
    return {row["vocabulary_item_id"]: LatestResult(row["outcome"], row["rating"]) for row in rows}


def reserve_next_card(
    connection: psycopg.Connection,
    ctx: RequestContext,
    session_id: str,
    clock: Clock,
    rng: Callable[[], float] | None = None,
) -> dict[str, Any]:
    """Reserve the next eligible word or report why none is available.

    The batch row is locked for the whole reservation, so concurrent sessions
    of the same batch serialize: the quota cannot be exceeded and the
    ``(daily_batch_id, vocabulary_item_id)`` unique constraint backs the
    no-repeat rule.
    """
    with connection.transaction():
        session = _find_session(connection, ctx, session_id, lock_batch=True)
        presented = _presented_in_batch(connection, session["daily_batch_id"])
        limit = session["word_limit_snapshot"]

        if session["status"] == "complete":
            return {"kind": "session_complete", "quota": _quota(limit, presented)}
        if session["status"] != "active":
            raise conflict("SESSION_NOT_ACTIVE", "The session is not active.")

        current = _current_card(connection, session["id"])
        if current is not None and current["state"] == "awaiting_answer":
            raise conflict("CARD_NOT_ASSESSED", "The current card is awaiting an answer.")
        if current is not None and current["state"] == "assessed":
            raise conflict("CARD_NOT_RATED", "Rate the current card before requesting the next one.")

        if presented >= limit:
            return {"kind": "daily_limit_reached", "quota": _quota(limit, presented)}

        candidates = _eligible_items(connection, session)
        if not candidates:
            return {"kind": "no_matching_words", "quota": _quota(limit, presented)}

        latest = _latest_results(connection, ctx, session, candidates)
        item_id = choose_weighted(candidates, latest, rng) if rng else choose_weighted(candidates, latest)
        ordinal = 1 if current is None else current["ordinal"] + 1
        now = clock()
        row = _one(
            connection,
            """
            INSERT INTO decks.card_presentation (daily_batch_id, session_id, vocabulary_item_id, ordinal, presented_at)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING id
            """,
            (session["daily_batch_id"], session["id"], item_id, ordinal, now),
        )
        assert row is not None
        connection.execute("UPDATE decks.practice_session SET updated_at = %s WHERE id = %s", (now, session["id"]))
        card = _find_card(connection, ctx, str(row["id"]))
        return {"kind": "card", "card": _card(connection, card), "quota": _quota(limit, presented + 1)}


# ---------------------------------------------------------------------------
# Answers
# ---------------------------------------------------------------------------


def _request_hash(card_id: UUID, answer: str) -> str:
    payload = json.dumps({"answer": answer, "card_id": str(card_id)}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _rating_body(card_id: UUID, value: int, recorded_at: datetime) -> dict[str, Any]:
    return {"card_id": str(card_id), "value": value, "recorded_at": _timestamp(recorded_at)}


_ASSESSMENT_SELECT = """
    SELECT aa.id, aa.card_presentation_id, aa.idempotency_key, aa.request_hash, aa.submitted_answer,
           aa.outcome, aa.edit_distance, aa.error_percent, aa.canonical_answer_snapshot,
           aa.threshold_snapshot, aa.assessed_at,
           b.user_id, b.learning_language,
           dr.value AS rating_value, dr.created_at AS rating_recorded_at
    FROM decks.answer_assessment aa
    JOIN decks.card_presentation cp ON cp.id = aa.card_presentation_id
    JOIN decks.daily_batch b ON b.id = cp.daily_batch_id
    LEFT JOIN decks.difficulty_rating dr ON dr.answer_assessment_id = aa.id
"""


def _assessment_by_key(connection: psycopg.Connection, key: str) -> Row | None:
    return _one(connection, f"{_ASSESSMENT_SELECT} WHERE aa.idempotency_key = %s", (key,))


def _assessment_body(row: Row) -> dict[str, Any]:
    rating = None
    if row["rating_value"] is not None:
        rating = _rating_body(row["card_presentation_id"], row["rating_value"], row["rating_recorded_at"])
    return {
        "card_id": str(row["card_presentation_id"]),
        "answer": row["submitted_answer"],
        "outcome": row["outcome"],
        "color": {"exact": "green", "near": "yellow", "incorrect": "red"}[row["outcome"]],
        "canonical_answer": row["canonical_answer_snapshot"],
        "edit_distance": row["edit_distance"],
        "error_percentage": float(row["error_percent"]),
        "threshold_percentage": float(row["threshold_snapshot"]),
        "assessed_at": _timestamp(row["assessed_at"]),
        "rating": rating,
    }


def _replay(existing: Row, ctx: RequestContext, request_hash: str) -> dict[str, Any]:
    """Return the stored result for an identical replay, otherwise conflict (D-021)."""
    if existing["user_id"] == ctx.user_id and existing["request_hash"] == request_hash:
        return _assessment_body(existing)
    raise conflict("IDEMPOTENCY_KEY_REUSED", "The idempotency key was already used with a different request.")


def submit_answer(
    connection: psycopg.Connection, ctx: RequestContext, card_id: str, answer: str, key: str, clock: Clock
) -> dict[str, Any]:
    """Assess and persist one answer per card, atomically with its idempotency key."""
    with connection.transaction():
        card = _find_card(connection, ctx, card_id, lock=True)
        request_hash = _request_hash(card["id"], answer)

        existing = _assessment_by_key(connection, key)
        if existing is not None:
            return _replay(existing, ctx, request_hash)
        if card["assessment_id"] is not None:
            raise conflict("CARD_ALREADY_ASSESSED", "The card already has an assessment.")
        if card["session_status"] != "active":
            raise conflict("SESSION_NOT_ACTIVE", "The session is not active.")

        accepted_rows = _all(
            connection,
            """
            SELECT id, answer_text FROM decks.accepted_answer
            WHERE vocabulary_item_id = %s AND interface_locale = %s
            ORDER BY created_at, id
            """,
            (card["vocabulary_item_id"], card["interface_locale"]),
        )
        if not accepted_rows:
            raise RuntimeError("card has no accepted answer for its session locale")
        threshold = _settings(connection).near_threshold_percent
        result = assess_answer(
            answer, [AcceptedAnswer(row["id"], row["answer_text"]) for row in accepted_rows], threshold
        )

        try:
            with connection.transaction():
                connection.execute(
                    """
                    INSERT INTO decks.answer_assessment
                        (card_presentation_id, idempotency_key, request_hash, submitted_answer, outcome,
                         edit_distance, error_percent, accepted_answer_id, canonical_answer_snapshot,
                         threshold_snapshot, assessed_at)
                    VALUES (%s, %s, %s, %s, %s, %s, round(%s::numeric, 4), %s, %s, %s, %s)
                    """,
                    (
                        card["id"],
                        key,
                        request_hash,
                        answer,
                        result.outcome,
                        result.edit_distance,
                        result.error_percentage,
                        result.canonical.ref,
                        result.canonical.text,
                        threshold,
                        clock(),
                    ),
                )
        except pg_errors.UniqueViolation:
            # A concurrent request stored this key or this card first.
            existing = _assessment_by_key(connection, key)
            if existing is not None:
                return _replay(existing, ctx, request_hash)
            raise conflict("CARD_ALREADY_ASSESSED", "The card already has an assessment.") from None

        connection.execute(
            "UPDATE decks.practice_session SET updated_at = %s WHERE id = %s", (clock(), card["session_id"])
        )
        stored = _assessment_by_key(connection, key)
        assert stored is not None
        return _assessment_body(stored)


# ---------------------------------------------------------------------------
# Ratings
# ---------------------------------------------------------------------------


def set_rating(
    connection: psycopg.Connection, ctx: RequestContext, card_id: str, value: int, clock: Clock
) -> dict[str, Any]:
    """Record the 1..5 difficulty rating once, after assessment; same value replays."""
    with connection.transaction():
        card = _find_card(connection, ctx, card_id, lock=True)
        if card["assessment_id"] is None:
            raise conflict("CARD_NOT_ASSESSED", "The card has no assessment yet.")

        def existing_rating() -> Row | None:
            return _one(
                connection,
                "SELECT value, created_at FROM decks.difficulty_rating WHERE answer_assessment_id = %s",
                (card["assessment_id"],),
            )

        def replay(row: Row) -> dict[str, Any]:
            if row["value"] != value:
                raise conflict("RATING_ALREADY_RECORDED", "A different rating was already recorded for this card.")
            return _rating_body(card["id"], row["value"], row["created_at"])

        stored = existing_rating()
        if stored is not None:
            return replay(stored)

        now = clock()
        try:
            with connection.transaction():
                connection.execute(
                    "INSERT INTO decks.difficulty_rating (answer_assessment_id, value, created_at) VALUES (%s, %s, %s)",
                    (card["assessment_id"], value, now),
                )
        except pg_errors.UniqueViolation:
            stored = existing_rating()
            assert stored is not None
            return replay(stored)
        connection.execute("UPDATE decks.practice_session SET updated_at = %s WHERE id = %s", (now, card["session_id"]))
        return _rating_body(card["id"], value, now)


# ---------------------------------------------------------------------------
# Progress
# ---------------------------------------------------------------------------


def get_progress(connection: psycopg.Connection, ctx: RequestContext, period: str) -> dict[str, Any]:
    """Aggregates of persisted assessments in the calendar period (any interface locale).

    Progress is separated by user, learning language and CEFR level (the
    current ``X-CEFR-Level`` compared with each attempt's batch snapshot).
    """
    starts_at, ends_at = period_bounds(period, ctx.local_date, ctx.zone)
    with connection.transaction():
        row = _one(
            connection,
            """
            SELECT count(*) AS attempts,
                   count(*) FILTER (WHERE aa.outcome = 'exact') AS exact,
                   count(*) FILTER (WHERE aa.outcome = 'near') AS near,
                   count(*) FILTER (WHERE aa.outcome = 'incorrect') AS incorrect,
                   avg(dr.value) AS mean_difficulty
            FROM decks.answer_assessment aa
            JOIN decks.card_presentation cp ON cp.id = aa.card_presentation_id
            JOIN decks.daily_batch b ON b.id = cp.daily_batch_id
            LEFT JOIN decks.difficulty_rating dr ON dr.answer_assessment_id = aa.id
            WHERE b.user_id = %s AND b.learning_language = %s AND b.cefr_level = %s
              AND aa.assessed_at >= %s AND aa.assessed_at < %s
            """,
            (ctx.user_id, ctx.learning_language, ctx.cefr_level, starts_at, ends_at),
        )
    assert row is not None
    attempts = row["attempts"]
    successful = row["exact"] + row["near"]
    mean = row["mean_difficulty"]
    return {
        "period": period,
        "timezone": ctx.timezone,
        "starts_at": _timestamp(starts_at),
        "ends_at": _timestamp(ends_at),
        "attempts": attempts,
        "successful_attempts": successful,
        "success_rate": successful / attempts if attempts else None,
        "outcomes": {"exact": row["exact"], "near": row["near"], "incorrect": row["incorrect"]},
        "mean_difficulty": float(mean) if mean is not None else None,
    }
