// Integration tests: the progress-history screen with the real Decks HTTP
// adapter. HTTP is intercepted at the network boundary by MSW; the browser
// timezone comes from the process TZ and the clock is fixed so the local date
// differs from the UTC date.
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { createDecksApi } from '../../api/client';
import { DecksApiError } from '../../api/errors';
import type { ProgressPeriod, ProgressSummary } from '../../api/types';
import { learnerContext, problem } from '../../test/fixtures';
import { TEST_API_BASE_URL, type RecordedRequest } from '../../test/msw/decksHandlers';
import { progressHandlers, type ScriptedReply } from '../../test/msw/practiceHandlers';
import { emptyProgress, progressByPeriod } from '../../test/practiceFixtures';
import {
  EMPTY_HISTORY,
  expectNoBrokenValues,
  periodOption,
  waitForSummary,
} from '../../test/progressUi';
import { ProgressScreen } from './ProgressScreen';

const server = setupServer();
const originalTz = process.env.TZ;
let requests: RecordedRequest[];

// 2026-03-11T05:00Z is still 2026-03-10 in Los Angeles.
const LOS_ANGELES = {
  tz: 'America/Los_Angeles',
  now: '2026-03-11T05:00:00Z',
  localDate: '2026-03-10',
};

const allPeriods: Record<ProgressPeriod, ScriptedReply<ProgressSummary>[]> = {
  day: [progressByPeriod.day],
  week: [progressByPeriod.week],
  month: [progressByPeriod.month],
};

function renderProgress(
  byPeriod: Partial<Record<ProgressPeriod, ScriptedReply<ProgressSummary>[]>> = allPeriods,
) {
  server.use(...progressHandlers(requests, byPeriod));
  const api = createDecksApi({ baseUrl: TEST_API_BASE_URL, learnerContext });
  const user = userEvent.setup();
  render(<ProgressScreen api={api} />);
  return { user };
}

function requestedPeriods() {
  return requests
    .filter((r) => r.method === 'GET' && r.path === '/progress')
    .map((r) => new URLSearchParams(r.search).get('period'));
}

function expectContextHeaders(request: RecordedRequest) {
  expect(request.headers).toMatchObject({
    'x-user-id': learnerContext.userId,
    'x-learning-language': learnerContext.learningLanguage,
    'x-interface-locale': learnerContext.interfaceLocale,
    'x-cefr-level': learnerContext.cefrLevel,
    'x-device-timezone': LOS_ANGELES.tz,
    'x-local-date': LOS_ANGELES.localDate,
  });
}

beforeAll(() => server.listen({ onUnhandledFrame: 'error' }));
beforeEach(() => {
  requests = [];
  vi.useFakeTimers({ toFake: ['Date'] });
  process.env.TZ = LOS_ANGELES.tz;
  vi.setSystemTime(new Date(LOS_ANGELES.now));
});
afterEach(() => {
  server.resetHandlers();
  vi.useRealTimers();
  process.env.TZ = originalTz;
});
afterAll(() => server.close());

describe('ProgressScreen with the Decks HTTP API', () => {
  it('loads the day summary with the period query and context headers', async () => {
    renderProgress();

    await waitForSummary(progressByPeriod.day);
    expect(requestedPeriods()).toEqual(['day']);
    expect(requests[0]?.search).toBe('?period=day');
    for (const request of requests) expectContextHeaders(request);
  });

  it('requests GET /progress?period=week and ?period=month when the learner switches', async () => {
    const { user } = renderProgress();
    await waitForSummary(progressByPeriod.day);

    await user.click(await periodOption('week'));
    await waitForSummary(progressByPeriod.week);
    await user.click(await periodOption('month'));
    await waitForSummary(progressByPeriod.month);

    expect(requestedPeriods()).toEqual(['day', 'week', 'month']);
    for (const request of requests) expectContextHeaders(request);
  });

  it('renders an empty period with null aggregates', async () => {
    renderProgress({ day: [emptyProgress('day')] });

    expect(await screen.findByText(EMPTY_HISTORY)).toBeInTheDocument();
    const region = screen.queryByRole('region', { name: /summary/i });
    if (region) expectNoBrokenValues(region);
  });

  it('shows a Problem Details failure and recovers on retry', async () => {
    const unavailable = problem(503, 'DEPENDENCY_UNAVAILABLE', 'Decks storage is unavailable.');
    const { user } = renderProgress({ day: [{ problem: unavailable }, progressByPeriod.day] });

    expect(await screen.findByRole('alert')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /retry|try again/i }));

    await waitForSummary(progressByPeriod.day);
    expect(requestedPeriods()).toEqual(['day', 'day']);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('shows an error for a 400 INVALID_CONTEXT response', async () => {
    renderProgress({
      day: [
        {
          problem: problem(
            400,
            'INVALID_CONTEXT',
            'Request context headers are missing or malformed.',
          ),
        },
      ],
    });

    expect(await screen.findByRole('alert')).toBeInTheDocument();
  });
});

describe('Decks HTTP adapter — progress endpoint', () => {
  const api = () => createDecksApi({ baseUrl: TEST_API_BASE_URL, learnerContext });

  it('returns the ProgressSummary for the requested period, including null aggregates', async () => {
    server.use(...progressHandlers(requests, { month: [emptyProgress('month')] }));

    await expect(api().getProgress('month')).resolves.toEqual(emptyProgress('month'));
    expect(requests[0]?.path).toBe('/progress');
    expect(requests[0]?.search).toBe('?period=month');
    expectContextHeaders(requests[0]!);
  });

  it('rejects with DecksApiError carrying the Problem Details status and code', async () => {
    const invalid = problem(422, 'VALIDATION_ERROR', 'Request fields failed validation.', [
      { field: 'period', code: 'invalid', message: 'Unsupported period.' },
    ]);
    server.use(...progressHandlers(requests, { week: [{ problem: invalid }] }));

    const error = await api()
      .getProgress('week')
      .catch((e: unknown) => e);

    expect(error).toBeInstanceOf(DecksApiError);
    expect(error).toMatchObject({ status: 422, code: 'VALIDATION_ERROR', problem: invalid });
  });
});
