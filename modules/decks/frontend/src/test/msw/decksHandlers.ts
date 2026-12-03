// MSW handlers for the Decks endpoints used by the welcome screen. Each
// request is recorded so tests can assert headers, query and body.
import { http, HttpResponse, type HttpHandler } from 'msw';
import type {
  AvailableFilters,
  CreateSessionRequest,
  DailyBatchStatus,
  Problem,
  SessionSummary,
} from '../../api/types';
import { availableFilters, createdSession, dailyBatch, todaysSessions } from '../fixtures';

export const TEST_API_BASE_URL = 'http://decks.test/api/v1/decks';

export interface RecordedRequest {
  method: string;
  path: string;
  search: string;
  headers: Record<string, string>;
  body: unknown;
}

type Reply<T> = T | { problem: Problem };

export interface DecksApiState {
  dailyBatch: Reply<DailyBatchStatus>;
  filters: Reply<AvailableFilters>;
  sessions: Reply<SessionSummary[]>;
  createSession?: { problem: Problem };
}

export function problemResponse(problem: Problem) {
  return HttpResponse.json(problem, {
    status: problem.status,
    headers: { 'Content-Type': 'application/problem+json' },
  });
}

function isProblem<T>(reply: Reply<T>): reply is { problem: Problem } {
  return typeof reply === 'object' && reply !== null && 'problem' in reply;
}

export async function record(requests: RecordedRequest[], request: Request): Promise<void> {
  const url = new URL(request.url);
  const text = request.method === 'GET' ? '' : await request.clone().text();
  requests.push({
    method: request.method,
    path: url.pathname.replace(new URL(TEST_API_BASE_URL).pathname, ''),
    search: url.search,
    headers: Object.fromEntries(request.headers.entries()),
    body: text ? JSON.parse(text) : undefined,
  });
}

export function decksHandlers(
  requests: RecordedRequest[],
  state: Partial<DecksApiState> = {},
): HttpHandler[] {
  const current: DecksApiState = {
    dailyBatch,
    filters: availableFilters,
    sessions: todaysSessions,
    ...state,
  };
  return [
    http.get(`${TEST_API_BASE_URL}/daily-batch`, async ({ request }) => {
      await record(requests, request);
      const reply = current.dailyBatch;
      return isProblem(reply) ? problemResponse(reply.problem) : HttpResponse.json(reply);
    }),
    http.get(`${TEST_API_BASE_URL}/filters`, async ({ request }) => {
      await record(requests, request);
      const reply = current.filters;
      return isProblem(reply) ? problemResponse(reply.problem) : HttpResponse.json(reply);
    }),
    http.get(`${TEST_API_BASE_URL}/sessions`, async ({ request }) => {
      await record(requests, request);
      const reply = current.sessions;
      if (isProblem(reply)) return problemResponse(reply.problem);
      const status = new URL(request.url).searchParams.get('status');
      const items = status ? reply.filter((session) => session.status === status) : reply;
      return HttpResponse.json({ items });
    }),
    http.post(`${TEST_API_BASE_URL}/sessions`, async ({ request }) => {
      await record(requests, request);
      if (current.createSession) return problemResponse(current.createSession.problem);
      const body = (await request.json()) as CreateSessionRequest;
      return HttpResponse.json(createdSession(body.filters), { status: 201 });
    }),
  ];
}
