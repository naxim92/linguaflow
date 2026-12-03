// MSW handlers for the card-practice and progress-history endpoints. Each
// endpoint answers from a scripted queue: every request takes the next reply
// and the last reply repeats. Requests are recorded for header/body/query
// assertions.
import { http, HttpResponse, type HttpHandler } from 'msw';
import type {
  AnswerAssessment,
  NextCardResult,
  Problem,
  ProgressPeriod,
  ProgressSummary,
  Rating,
  Session,
} from '../../api/types';
import { TEST_API_BASE_URL, problemResponse, record, type RecordedRequest } from './decksHandlers';

/** A JSON body, a Problem Details failure, or a dropped connection. */
export type ScriptedReply<T> = T | { problem: Problem } | { networkError: true };

export interface CardPracticeScript {
  getSession?: ScriptedReply<Session>[];
  nextCard?: ScriptedReply<NextCardResult>[];
  answer?: ScriptedReply<AnswerAssessment>[];
  rating?: ScriptedReply<Rating>[];
}

function reply<T extends object>(queue: ScriptedReply<T>[] | undefined, endpoint: string) {
  const next = queue && queue.length > 1 ? queue.shift() : queue?.[0];
  if (next === undefined) {
    return HttpResponse.json(
      { detail: `No scripted reply for ${endpoint}` },
      { status: 500, headers: { 'Content-Type': 'application/problem+json' } },
    );
  }
  if ('networkError' in next) return HttpResponse.error();
  if ('problem' in next) return problemResponse(next.problem);
  return HttpResponse.json(next);
}

export function cardPracticeHandlers(
  requests: RecordedRequest[],
  script: CardPracticeScript,
): HttpHandler[] {
  const queues = {
    getSession: [...(script.getSession ?? [])],
    nextCard: [...(script.nextCard ?? [])],
    answer: [...(script.answer ?? [])],
    rating: [...(script.rating ?? [])],
  };
  return [
    http.get(`${TEST_API_BASE_URL}/sessions/:sessionId`, async ({ request }) => {
      await record(requests, request);
      return reply(queues.getSession, 'GET /sessions/{sessionId}');
    }),
    http.post(`${TEST_API_BASE_URL}/sessions/:sessionId/next-card`, async ({ request }) => {
      await record(requests, request);
      return reply(queues.nextCard, 'POST /sessions/{sessionId}/next-card');
    }),
    http.post(`${TEST_API_BASE_URL}/cards/:cardId/answer`, async ({ request }) => {
      await record(requests, request);
      return reply(queues.answer, 'POST /cards/{cardId}/answer');
    }),
    http.put(`${TEST_API_BASE_URL}/cards/:cardId/rating`, async ({ request }) => {
      await record(requests, request);
      return reply(queues.rating, 'PUT /cards/{cardId}/rating');
    }),
  ];
}

/**
 * `GET /progress`: answers by the `period` query. A period mapped to an array
 * is a scripted queue; a missing period answers 500.
 */
export function progressHandlers(
  requests: RecordedRequest[],
  byPeriod: Partial<Record<ProgressPeriod, ScriptedReply<ProgressSummary>[]>>,
): HttpHandler[] {
  const queues = Object.fromEntries(
    Object.entries(byPeriod).map(([period, queue]) => [period, [...queue]]),
  ) as Partial<Record<string, ScriptedReply<ProgressSummary>[]>>;
  return [
    http.get(`${TEST_API_BASE_URL}/progress`, async ({ request }) => {
      await record(requests, request);
      const period = new URL(request.url).searchParams.get('period') ?? '';
      return reply(queues[period], `GET /progress?period=${period}`);
    }),
  ];
}
