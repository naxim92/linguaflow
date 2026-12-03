// Deterministic Decks API payloads for card-practice and progress-history
// tests. Typed with the declarations generated from openapi.yaml, so a
// contract change that breaks them fails `npm run typecheck`.
import type {
  AnswerAssessment,
  AssessmentOutcome,
  Card,
  CardState,
  NextCardResult,
  ProgressPeriod,
  ProgressSummary,
  QuotaUsage,
  Rating,
  Session,
} from '../api/types';
import { BATCH_ID } from './fixtures';

export const PRACTICE_SESSION_ID = '5e551011-aaaa-4bbb-8ccc-000000000010';
export const CAT_CARD_ID = 'ca4d0001-aaaa-4bbb-8ccc-000000000101';
export const DOG_CARD_ID = 'ca4d0002-aaaa-4bbb-8ccc-000000000102';

export function card(id: string, prompt: string, state: CardState = 'awaiting_answer'): Card {
  return {
    id,
    session_id: PRACTICE_SESSION_ID,
    prompt,
    learning_language: 'en',
    interface_locale: 'ru-RU',
    part_of_speech: 'noun',
    tags: ['animals'],
    state,
    presented_at: '2026-03-10T22:31:00Z',
  };
}

export const catCard = card(CAT_CARD_ID, 'cat');
export const dogCard = card(DOG_CARD_ID, 'dog');

/** Canonical answers the backend returns; the client never derives them. */
export const CANONICAL = { cat: 'кошка', dog: 'собака' } as const;

export function practiceSession(currentCard: Card | null = null, presentedCount = 3): Session {
  return {
    id: PRACTICE_SESSION_ID,
    status: 'active',
    learning_language: 'en',
    interface_locale: 'ru-RU',
    cefr_level: 'B1',
    filters: { tags: ['animals'], parts_of_speech: [] },
    created_at: '2026-03-10T22:30:00Z',
    presented_count: presentedCount,
    daily_batch_id: BATCH_ID,
    updated_at: '2026-03-10T22:31:00Z',
    current_card: currentCard,
  };
}

export function quota(presented: number, limit = 20): QuotaUsage {
  return { limit, presented, remaining: Math.max(limit - presented, 0) };
}

export function nextCard(reserved: Card, presented = 6): NextCardResult {
  return { kind: 'card', card: reserved, quota: quota(presented) };
}

export type TerminalKind = 'session_complete' | 'daily_limit_reached' | 'no_matching_words';

export function terminal(kind: TerminalKind, presented = 6): NextCardResult {
  return { kind, quota: quota(kind === 'daily_limit_reached' ? 20 : presented) };
}

const COLOR: Record<AssessmentOutcome, AnswerAssessment['color']> = {
  exact: 'green',
  near: 'yellow',
  incorrect: 'red',
};

/** `AnswerAssessment` as the backend returns it for `answer`. */
export function assessment(
  cardId: string,
  answer: string,
  outcome: AssessmentOutcome,
  canonicalAnswer: string,
): AnswerAssessment {
  return {
    card_id: cardId,
    answer,
    outcome,
    color: COLOR[outcome],
    canonical_answer: canonicalAnswer,
    edit_distance: outcome === 'exact' ? 0 : outcome === 'near' ? 1 : 5,
    error_percentage: outcome === 'exact' ? 0 : outcome === 'near' ? 20 : 100,
    threshold_percentage: 25,
    assessed_at: '2026-03-10T22:32:00Z',
    rating: null,
  };
}

export function rating(cardId: string, value: number): Rating {
  return { card_id: cardId, value, recorded_at: '2026-03-10T22:33:00Z' };
}

const PERIOD_RANGE: Record<ProgressPeriod, { starts_at: string; ends_at: string }> = {
  day: { starts_at: '2026-03-10T15:00:00Z', ends_at: '2026-03-11T15:00:00Z' },
  week: { starts_at: '2026-03-08T15:00:00Z', ends_at: '2026-03-15T15:00:00Z' },
  month: { starts_at: '2026-02-28T15:00:00Z', ends_at: '2026-03-31T15:00:00Z' },
};

/**
 * Backend progress summaries with distinct numbers per period, so a test can
 * tell which period's response is on screen.
 *
 * day:   12 attempts,  9 successful (7 exact, 2 near, 3 incorrect),    75%,   2.4
 * week:  48 attempts, 30 successful (22 exact, 8 near, 18 incorrect), 62.5%, 3.1
 * month: 160 attempts, 136 successful (101 exact, 35 near, 24 incorrect), 85%, 1.7
 */
export const progressByPeriod: Record<ProgressPeriod, ProgressSummary> = {
  day: {
    period: 'day',
    timezone: 'Asia/Tokyo',
    ...PERIOD_RANGE.day,
    attempts: 12,
    successful_attempts: 9,
    success_rate: 0.75,
    outcomes: { exact: 7, near: 2, incorrect: 3 },
    mean_difficulty: 2.4,
  },
  week: {
    period: 'week',
    timezone: 'Asia/Tokyo',
    ...PERIOD_RANGE.week,
    attempts: 48,
    successful_attempts: 30,
    success_rate: 0.625,
    outcomes: { exact: 22, near: 8, incorrect: 18 },
    mean_difficulty: 3.1,
  },
  month: {
    period: 'month',
    timezone: 'Asia/Tokyo',
    ...PERIOD_RANGE.month,
    attempts: 160,
    successful_attempts: 136,
    success_rate: 0.85,
    outcomes: { exact: 101, near: 35, incorrect: 24 },
    mean_difficulty: 1.7,
  },
};

/** A period with no attempts: aggregates the backend cannot compute are null. */
export function emptyProgress(period: ProgressPeriod = 'day'): ProgressSummary {
  return {
    period,
    timezone: 'Asia/Tokyo',
    ...PERIOD_RANGE[period],
    attempts: 0,
    successful_attempts: 0,
    success_rate: null,
    outcomes: { exact: 0, near: 0, incorrect: 0 },
    mean_difficulty: null,
  };
}

/** Attempts exist but none were rated yet: `mean_difficulty` is null. */
export const unratedDayProgress: ProgressSummary = {
  ...progressByPeriod.day,
  attempts: 4,
  successful_attempts: 1,
  success_rate: 0.25,
  outcomes: { exact: 1, near: 0, incorrect: 3 },
  mean_difficulty: null,
};
