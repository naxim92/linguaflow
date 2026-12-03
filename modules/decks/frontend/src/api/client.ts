import type { LearnerContext } from '../context/learnerContext';
import { DecksApiError } from './errors';
import type {
  AnswerAssessment,
  AvailableFilters,
  CreateSessionRequest,
  DailyBatchStatus,
  NextCardResult,
  Problem,
  ProgressPeriod,
  ProgressSummary,
  Rating,
  Session,
  SessionFilters,
  SessionStatus,
  SessionSummary,
  SetRatingRequest,
  SubmitAnswerRequest,
} from './types';

/**
 * Decks API operations used by the practice-start (welcome) screen.
 *
 * Every request must carry the learner context headers (`X-User-Id`,
 * `X-Learning-Language`, `X-Interface-Locale`, `X-CEFR-Level`) plus the
 * browser's IANA timezone (`X-Device-Timezone`) and the current local date in
 * that timezone (`X-Local-Date`, `YYYY-MM-DD`), computed per request.
 * Failures reject with `DecksApiError`.
 */
export interface DecksApi {
  getDailyBatch(): Promise<DailyBatchStatus>;
  getAvailableFilters(): Promise<AvailableFilters>;
  listSessions(query?: { status?: SessionStatus }): Promise<SessionSummary[]>;
  createSession(filters: SessionFilters): Promise<Session>;
}

/**
 * Decks API operations used by the card-practice screen. Same headers and
 * error behavior as `DecksApi`.
 *
 * `submitAnswer` sends `idempotencyKey` as the `Idempotency-Key` header and
 * `request` as the JSON body unchanged. The caller owns the key: a retry of an
 * unconfirmed answer must pass the same key with the identical card and body.
 */
export interface CardPracticeApi {
  /** `GET /sessions/{sessionId}`. */
  getSession(sessionId: string): Promise<Session>;
  /** `POST /sessions/{sessionId}/next-card`. */
  reserveNextCard(sessionId: string): Promise<NextCardResult>;
  /** `POST /cards/{cardId}/answer`. */
  submitAnswer(
    cardId: string,
    request: SubmitAnswerRequest,
    idempotencyKey: string,
  ): Promise<AnswerAssessment>;
  /** `PUT /cards/{cardId}/rating`. */
  setCardRating(cardId: string, request: SetRatingRequest): Promise<Rating>;
}

/** Decks API operations used by the progress-history screen. */
export interface ProgressApi {
  /** `GET /progress?period=...`. */
  getProgress(period: ProgressPeriod): Promise<ProgressSummary>;
}

/** The full Decks HTTP adapter returned by `createDecksApi`. */
export type DecksHttpApi = DecksApi & CardPracticeApi & ProgressApi;

/** A fresh opaque idempotency key (UUID v4; also outside secure contexts). */
export function newIdempotencyKey(): string {
  const crypto = globalThis.crypto;
  if (typeof crypto?.randomUUID === 'function') return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6]! & 0x0f) | 0x40;
  bytes[8] = (bytes[8]! & 0x3f) | 0x80;
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

export interface DecksApiOptions {
  /** Base URL of the versioned Decks API, for example `/api/v1/decks`. */
  baseUrl: string;
  learnerContext: LearnerContext;
  /** Injectable for tests; defaults to the global `fetch`. */
  fetch?: typeof fetch;
}

/** The browser/system IANA timezone, read fresh for every request. */
export function browserTimezone(): string {
  return new Intl.DateTimeFormat().resolvedOptions().timeZone;
}

/** The current calendar date (`YYYY-MM-DD`) in `timeZone`. */
export function localDate(timeZone: string, now: Date = new Date()): string {
  const parts = new Intl.DateTimeFormat('en-US', {
    timeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(now);
  const part = (type: Intl.DateTimeFormatPartTypes) =>
    parts.find((p) => p.type === type)?.value ?? '';
  return `${part('year')}-${part('month')}-${part('day')}`;
}

/** Common Decks request headers; timezone and local date are recomputed on each call. */
export function contextHeaders(context: LearnerContext): Record<string, string> {
  const timezone = browserTimezone();
  return {
    'X-User-Id': context.userId,
    'X-Learning-Language': context.learningLanguage,
    'X-Interface-Locale': context.interfaceLocale,
    'X-CEFR-Level': context.cefrLevel,
    'X-Device-Timezone': timezone,
    'X-Local-Date': localDate(timezone),
  };
}

function isProblem(value: unknown): value is Problem {
  return (
    typeof value === 'object' &&
    value !== null &&
    typeof (value as Problem).status === 'number' &&
    typeof (value as Problem).code === 'string'
  );
}

async function toError(response: Response): Promise<DecksApiError> {
  const contentType = response.headers.get('content-type') ?? '';
  if (/json/i.test(contentType)) {
    try {
      const body: unknown = await response.json();
      if (isProblem(body)) return new DecksApiError(response.status, body);
    } catch {
      // Fall through to a status-only error for malformed bodies.
    }
  }
  return new DecksApiError(response.status);
}

export function createDecksApi(options: DecksApiOptions): DecksHttpApi {
  const baseUrl = options.baseUrl.replace(/\/+$/, '');
  const doFetch = options.fetch ?? ((input, init) => globalThis.fetch(input, init));

  async function request<T>(
    method: string,
    path: string,
    body?: unknown,
    extraHeaders: Record<string, string> = {},
  ): Promise<T> {
    const headers: Record<string, string> = {
      Accept: 'application/json',
      ...contextHeaders(options.learnerContext),
      ...extraHeaders,
    };
    if (body !== undefined) headers['Content-Type'] = 'application/json';

    let response: Response;
    try {
      response = await doFetch(`${baseUrl}${path}`, {
        method,
        headers,
        body: body === undefined ? null : JSON.stringify(body),
      });
    } catch (cause) {
      const error = new DecksApiError(0, undefined, 'The Decks service could not be reached.');
      (error as Error).cause = cause;
      throw error;
    }
    if (!response.ok) throw await toError(response);
    return (await response.json()) as T;
  }

  return {
    getDailyBatch: () => request<DailyBatchStatus>('GET', '/daily-batch'),
    getAvailableFilters: () => request<AvailableFilters>('GET', '/filters'),
    listSessions: async (query = {}) => {
      const search = query.status ? `?${new URLSearchParams({ status: query.status })}` : '';
      const page = await request<{ items: SessionSummary[] }>('GET', `/sessions${search}`);
      return page.items;
    },
    createSession: (filters) => {
      const payload: CreateSessionRequest = {
        filters: { tags: filters.tags ?? [], parts_of_speech: filters.parts_of_speech ?? [] },
      };
      return request<Session>('POST', '/sessions', payload);
    },
    getSession: (sessionId) =>
      request<Session>('GET', `/sessions/${encodeURIComponent(sessionId)}`),
    reserveNextCard: (sessionId) =>
      request<NextCardResult>('POST', `/sessions/${encodeURIComponent(sessionId)}/next-card`),
    submitAnswer: (cardId, payload, idempotencyKey) =>
      request<AnswerAssessment>('POST', `/cards/${encodeURIComponent(cardId)}/answer`, payload, {
        'Idempotency-Key': idempotencyKey,
      }),
    setCardRating: (cardId, payload) =>
      request<Rating>('PUT', `/cards/${encodeURIComponent(cardId)}/rating`, payload),
    getProgress: (period) =>
      request<ProgressSummary>('GET', `/progress?${new URLSearchParams({ period })}`),
  };
}
