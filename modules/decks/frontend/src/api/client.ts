import type { LearnerContext } from '../context/learnerContext';
import type {
  AnswerAssessment,
  AvailableFilters,
  DailyBatchStatus,
  NextCardResult,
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

export interface DecksApiOptions {
  /** Base URL of the versioned Decks API, for example `/api/v1/decks`. */
  baseUrl: string;
  learnerContext: LearnerContext;
}

function notImplemented(operation: string): never {
  throw new Error(`DecksApi.${operation} is not implemented yet`);
}

/**
 * Test-first scaffold: the HTTP adapter is implemented together with the
 * welcome, card-practice and progress-history screens. Until then every
 * operation throws.
 */
export function createDecksApi(options: DecksApiOptions): DecksHttpApi {
  void options;
  return {
    getDailyBatch: () => notImplemented('getDailyBatch'),
    getAvailableFilters: () => notImplemented('getAvailableFilters'),
    listSessions: () => notImplemented('listSessions'),
    createSession: () => notImplemented('createSession'),
    getSession: () => notImplemented('getSession'),
    reserveNextCard: () => notImplemented('reserveNextCard'),
    submitAnswer: () => notImplemented('submitAnswer'),
    setCardRating: () => notImplemented('setCardRating'),
    getProgress: () => notImplemented('getProgress'),
  };
}
