"""Decks API router: thin HTTP layer over ``decks_api.service``.

Routes, statuses and bodies follow docs/modules/decks/openapi.yaml. The
context dependency is declared before the database dependency, so malformed
context is rejected (400) before a connection is opened.
"""

from __future__ import annotations

from typing import Annotated, Any

import psycopg
from fastapi import APIRouter, Depends, Query, Request

from decks_api import service
from decks_api.context import RequestContext, get_idempotency_key, get_request_context
from decks_api.dependencies import Clock, get_clock, get_db_connection
from decks_api.domain.periods import PERIODS
from decks_api.problems import FieldError, invalid_filter, validation_error
from decks_api.schemas import CreateSessionRequest, SetRatingRequest, SubmitAnswerRequest

DECKS_PREFIX = "/api/v1/decks"

SESSION_STATUSES = ("active", "complete", "abandoned")

router = APIRouter(tags=["decks"])

Context = Annotated[RequestContext, Depends(get_request_context)]
Connection = Annotated[psycopg.Connection, Depends(get_db_connection)]
ClockDep = Annotated[Clock, Depends(get_clock)]


@router.get("/daily-batch", operation_id="getCurrentDailyBatch")
def get_current_daily_batch(ctx: Context, connection: Connection) -> dict[str, Any]:
    return service.get_daily_batch(connection, ctx)


@router.get("/filters", operation_id="getAvailableFilters")
def get_available_filters(ctx: Context, connection: Connection) -> dict[str, Any]:
    return service.get_available_filters(connection, ctx)


@router.get("/sessions", operation_id="listSessions")
def list_sessions(ctx: Context, request: Request, connection: Connection) -> dict[str, Any]:
    status = request.query_params.get("status")
    if status is not None and status not in SESSION_STATUSES:
        raise invalid_filter(
            "Unsupported session status filter.",
            [FieldError("status", "invalid", "status must be one of active, complete, abandoned.")],
        )
    return service.list_sessions(connection, ctx, status)


@router.post("/sessions", operation_id="createSession", status_code=201)
def create_session(
    ctx: Context, body: CreateSessionRequest, connection: Connection, clock: ClockDep
) -> dict[str, Any]:
    return service.create_session(connection, ctx, body.filters, clock)


@router.get("/sessions/{sessionId}", operation_id="getSession")
def get_session(ctx: Context, sessionId: str, connection: Connection) -> dict[str, Any]:  # noqa: N803
    return service.get_session(connection, ctx, sessionId)


@router.post("/sessions/{sessionId}/next-card", operation_id="reserveNextCard")
def reserve_next_card(
    ctx: Context, sessionId: str, connection: Connection, clock: ClockDep  # noqa: N803
) -> dict[str, Any]:
    return service.reserve_next_card(connection, ctx, sessionId, clock)


@router.post("/cards/{cardId}/answer", operation_id="submitAnswer")
def submit_answer(
    ctx: Context,
    cardId: str,  # noqa: N803
    key: Annotated[str, Depends(get_idempotency_key)],
    body: SubmitAnswerRequest,
    connection: Connection,
    clock: ClockDep,
) -> dict[str, Any]:
    return service.submit_answer(connection, ctx, cardId, body.answer, key, clock)


@router.put("/cards/{cardId}/rating", operation_id="setCardDifficultyRating")
def set_card_difficulty_rating(
    ctx: Context, cardId: str, body: SetRatingRequest, connection: Connection, clock: ClockDep  # noqa: N803
) -> dict[str, Any]:
    return service.set_rating(connection, ctx, cardId, body.value, clock)


@router.get("/progress", operation_id="getProgress")
def get_progress(
    ctx: Context, connection: Connection, period: Annotated[str | None, Query()] = None
) -> dict[str, Any]:
    if period not in PERIODS:
        raise validation_error([FieldError("period", "invalid", "period must be one of day, week, month.")])
    return service.get_progress(connection, ctx, period)
