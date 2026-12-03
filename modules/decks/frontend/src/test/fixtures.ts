// Deterministic Decks API payloads for welcome-screen tests. They are typed
// with the declarations generated from openapi.yaml, so a contract change that
// breaks them fails `npm run typecheck`.
import type {
  AvailableFilters,
  DailyBatchStatus,
  Problem,
  Session,
  SessionFilters,
  SessionSummary,
} from '../api/types';
import type { LearnerContext } from '../context/learnerContext';

export const learnerContext: LearnerContext = {
  userId: 'learner-42',
  learningLanguage: 'en',
  interfaceLocale: 'ru-RU',
  cefrLevel: 'B1',
};

export const BATCH_ID = '0b7e9a52-3c1d-4f2a-9a61-6f0e1c2d3a41';
export const FOOD_SESSION_ID = '1a2b3c4d-1111-4aaa-8bbb-000000000001';
export const VERB_SESSION_ID = '1a2b3c4d-2222-4aaa-8bbb-000000000002';
export const COMPLETE_SESSION_ID = '1a2b3c4d-3333-4aaa-8bbb-000000000003';
export const CREATED_SESSION_ID = '9f8e7d6c-4444-4ccc-9ddd-000000000004';

export const dailyBatch: DailyBatchStatus = {
  batch_id: BATCH_ID,
  batch_date: '2026-03-11',
  timezone: 'Asia/Tokyo',
  learning_language: 'en',
  cefr_level: 'B1',
  quota_limit: 20,
  presented_count: 5,
  remaining_count: 15,
};

export const exhaustedDailyBatch: DailyBatchStatus = {
  ...dailyBatch,
  presented_count: 20,
  remaining_count: 0,
};

export const availableFilters: AvailableFilters = {
  tags: ['food', 'travel'],
  parts_of_speech: ['noun', 'verb'],
};

export const noAvailableFilters: AvailableFilters = { tags: [], parts_of_speech: [] };

export const foodSession: SessionSummary = {
  id: FOOD_SESSION_ID,
  status: 'active',
  learning_language: 'en',
  interface_locale: 'ru-RU',
  cefr_level: 'B1',
  filters: { tags: ['food'], parts_of_speech: [] },
  created_at: '2026-03-10T22:05:00Z',
  presented_count: 4,
};

export const verbSession: SessionSummary = {
  id: VERB_SESSION_ID,
  status: 'active',
  learning_language: 'en',
  interface_locale: 'ru-RU',
  cefr_level: 'B1',
  filters: { tags: [], parts_of_speech: ['verb'] },
  created_at: '2026-03-10T21:40:00Z',
  presented_count: 1,
};

export const completeSession: SessionSummary = {
  id: COMPLETE_SESSION_ID,
  status: 'complete',
  learning_language: 'en',
  interface_locale: 'ru-RU',
  cefr_level: 'B1',
  filters: { tags: ['travel'], parts_of_speech: [] },
  created_at: '2026-03-10T21:00:00Z',
  presented_count: 0,
};

/** Today's sessions, newest first, as `GET /sessions` returns them. */
export const todaysSessions: SessionSummary[] = [foodSession, verbSession, completeSession];

export function createdSession(filters: SessionFilters = {}): Session {
  return {
    id: CREATED_SESSION_ID,
    status: 'active',
    learning_language: 'en',
    interface_locale: 'ru-RU',
    cefr_level: 'B1',
    filters: { tags: filters.tags ?? [], parts_of_speech: filters.parts_of_speech ?? [] },
    created_at: '2026-03-10T22:30:00Z',
    presented_count: 0,
    daily_batch_id: BATCH_ID,
    updated_at: '2026-03-10T22:30:00Z',
    current_card: null,
  };
}

const PROBLEM_TITLES: Record<number, string> = {
  400: 'Bad Request',
  422: 'Unprocessable Content',
  503: 'Service Unavailable',
};

/** RFC 9457 Problem Details body in the Decks shape. */
export function problem(
  status: number,
  code: string,
  detail: string,
  errors?: Problem['errors'],
): Problem {
  return {
    type: 'about:blank',
    title: PROBLEM_TITLES[status] ?? 'Error',
    status,
    detail,
    code,
    request_id: `req-${code.toLowerCase()}`,
    ...(errors ? { errors } : {}),
  };
}

/** Filters with absent arrays treated as empty and values sorted, for order-free comparison. */
export function normalizeFilters(filters: SessionFilters | undefined): Required<SessionFilters> {
  return {
    tags: [...(filters?.tags ?? [])].sort(),
    parts_of_speech: [...(filters?.parts_of_speech ?? [])].sort(),
  };
}
