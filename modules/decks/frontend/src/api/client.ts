import type { LearnerContext } from '../context/learnerContext';
import type {
  AvailableFilters,
  DailyBatchStatus,
  Session,
  SessionFilters,
  SessionStatus,
  SessionSummary,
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
 * welcome screen. Until then every operation throws.
 */
export function createDecksApi(options: DecksApiOptions): DecksApi {
  void options;
  return {
    getDailyBatch: () => notImplemented('getDailyBatch'),
    getAvailableFilters: () => notImplemented('getAvailableFilters'),
    listSessions: () => notImplemented('listSessions'),
    createSession: () => notImplemented('createSession'),
  };
}
