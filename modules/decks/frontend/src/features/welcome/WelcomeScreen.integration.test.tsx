// Integration tests: the welcome screen with the real Decks HTTP adapter.
// HTTP is intercepted at the network boundary by MSW; the browser timezone
// comes from the process TZ and the clock is fixed so the local date differs
// from the UTC date.
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { createDecksApi } from '../../api/client';
import type { CreateSessionRequest } from '../../api/types';
import {
  CREATED_SESSION_ID,
  FOOD_SESSION_ID,
  learnerContext,
  normalizeFilters,
  problem,
} from '../../test/fixtures';
import {
  TEST_API_BASE_URL,
  decksHandlers,
  type DecksApiState,
  type RecordedRequest,
} from '../../test/msw/decksHandlers';
import { WelcomeScreen } from './WelcomeScreen';

const server = setupServer();
const originalTz = process.env.TZ;
let requests: RecordedRequest[];

// 2026-03-10T22:30Z is already 2026-03-11 in Tokyo.
const TOKYO = { tz: 'Asia/Tokyo', now: '2026-03-10T22:30:00Z', localDate: '2026-03-11' };
// 2026-03-11T05:00Z is still 2026-03-10 in Los Angeles.
const LOS_ANGELES = {
  tz: 'America/Los_Angeles',
  now: '2026-03-11T05:00:00Z',
  localDate: '2026-03-10',
};

function useBrowserRegion(region: { tz: string; now: string }) {
  process.env.TZ = region.tz;
  vi.setSystemTime(new Date(region.now));
}

function renderWelcome(state: Partial<DecksApiState> = {}) {
  server.use(...decksHandlers(requests, state));
  const api = createDecksApi({ baseUrl: TEST_API_BASE_URL, learnerContext });
  const onSessionStarted = vi.fn();
  const onResumeSession = vi.fn();
  const user = userEvent.setup();
  render(
    <WelcomeScreen
      api={api}
      learnerContext={learnerContext}
      onSessionStarted={onSessionStarted}
      onResumeSession={onResumeSession}
    />,
  );
  return { user, onSessionStarted, onResumeSession };
}

function requestsTo(method: string, path: string) {
  return requests.filter((r) => r.method === method && r.path === path);
}

async function waitForInitialLoad() {
  await waitFor(() => {
    expect(requestsTo('GET', '/daily-batch')).not.toHaveLength(0);
    expect(requestsTo('GET', '/filters')).not.toHaveLength(0);
    expect(requestsTo('GET', '/sessions')).not.toHaveLength(0);
  });
}

function expectContextHeaders(request: RecordedRequest, localDate: string, timezone: string) {
  expect(request.headers).toMatchObject({
    'x-user-id': learnerContext.userId,
    'x-learning-language': learnerContext.learningLanguage,
    'x-interface-locale': learnerContext.interfaceLocale,
    'x-cefr-level': learnerContext.cefrLevel,
    'x-device-timezone': timezone,
    'x-local-date': localDate,
  });
}

beforeAll(() => server.listen({ onUnhandledFrame: 'error' }));
beforeEach(() => {
  requests = [];
  vi.useFakeTimers({ toFake: ['Date'] });
  useBrowserRegion(TOKYO);
});
afterEach(() => {
  server.resetHandlers();
  vi.useRealTimers();
  process.env.TZ = originalTz;
});
afterAll(() => server.close());

describe('WelcomeScreen with the Decks HTTP API', () => {
  it('loads quota, filters and sessions over HTTP and renders the mapped responses', async () => {
    renderWelcome();

    const quota = await screen.findByRole('region', { name: /daily (quota|allowance)/i });
    expect(quota).toHaveTextContent(/\b5\b/);
    expect(quota).toHaveTextContent(/\b15\b/);
    expect(quota).toHaveTextContent(/\b20\b/);

    const tags = await screen.findByRole('group', { name: /tags/i });
    expect(within(tags).getAllByRole('checkbox')).toHaveLength(2);
    expect(within(tags).getByRole('checkbox', { name: 'food' })).toBeInTheDocument();
    expect(within(tags).getByRole('checkbox', { name: 'travel' })).toBeInTheDocument();
    const partsOfSpeech = screen.getByRole('group', { name: /parts? of speech/i });
    expect(within(partsOfSpeech).getByRole('checkbox', { name: 'noun' })).toBeInTheDocument();
    expect(within(partsOfSpeech).getByRole('checkbox', { name: 'verb' })).toBeInTheDocument();

    const list = await screen.findByRole('list', { name: /unfinished sessions/i });
    expect(within(list).getAllByRole('button', { name: /resume/i })).toHaveLength(2);
  });

  it('sends learner context, browser timezone and local date with every welcome request', async () => {
    const { user } = renderWelcome();
    await waitForInitialLoad();

    await user.click(await screen.findByRole('button', { name: /start (a )?new session/i }));
    await waitFor(() => expect(requestsTo('POST', '/sessions')).toHaveLength(1));

    expect(requests.length).toBeGreaterThanOrEqual(4);
    for (const request of requests) {
      expectContextHeaders(request, TOKYO.localDate, TOKYO.tz);
    }
  });

  it('derives the local date from the browser timezone, not from UTC', async () => {
    useBrowserRegion(LOS_ANGELES);
    renderWelcome();
    await waitForInitialLoad();

    for (const request of requests) {
      expectContextHeaders(request, LOS_ANGELES.localDate, LOS_ANGELES.tz);
    }
  });

  it('creates a session with the selected filters and hands over the API session', async () => {
    const { user, onSessionStarted } = renderWelcome();

    await user.click(
      within(await screen.findByRole('group', { name: /tags/i })).getByRole('checkbox', {
        name: 'food',
      }),
    );
    await user.click(
      within(screen.getByRole('group', { name: /parts? of speech/i })).getByRole('checkbox', {
        name: 'verb',
      }),
    );
    await user.click(screen.getByRole('button', { name: /start (a )?new session/i }));

    await waitFor(() => expect(requestsTo('POST', '/sessions')).toHaveLength(1));
    const [post] = requestsTo('POST', '/sessions');
    expect(post?.headers['content-type']).toMatch(/^application\/json/);
    expect(normalizeFilters((post?.body as CreateSessionRequest).filters)).toEqual({
      tags: ['food'],
      parts_of_speech: ['verb'],
    });
    await waitFor(() => expect(onSessionStarted).toHaveBeenCalledTimes(1));
    expect(onSessionStarted).toHaveBeenCalledWith(
      expect.objectContaining({
        id: CREATED_SESSION_ID,
        status: 'active',
        filters: { tags: ['food'], parts_of_speech: ['verb'] },
        current_card: null,
      }),
    );
  });

  it('creates an unfiltered session when no filter is selected', async () => {
    const { user, onSessionStarted } = renderWelcome();

    await user.click(await screen.findByRole('button', { name: /start (a )?new session/i }));

    await waitFor(() => expect(requestsTo('POST', '/sessions')).toHaveLength(1));
    const body = requestsTo('POST', '/sessions')[0]?.body as CreateSessionRequest;
    expect(normalizeFilters(body.filters)).toEqual({ tags: [], parts_of_speech: [] });
    await waitFor(() =>
      expect(onSessionStarted).toHaveBeenCalledWith(
        expect.objectContaining({ id: CREATED_SESSION_ID }),
      ),
    );
  });

  it('resumes an unfinished session from GET /sessions without creating one', async () => {
    const { user, onResumeSession } = renderWelcome();

    const list = await screen.findByRole('list', { name: /unfinished sessions/i });
    const foodItem = within(list)
      .getAllByRole('listitem')
      .find((item) => /food/.test(item.textContent ?? ''));
    expect(foodItem).toBeDefined();
    await user.click(within(foodItem!).getByRole('button', { name: /resume/i }));

    expect(onResumeSession).toHaveBeenCalledWith(
      expect.objectContaining({ id: FOOD_SESSION_ID, status: 'active' }),
    );
    expect(requestsTo('POST', '/sessions')).toHaveLength(0);
  });

  it('shows an exhausted allowance reported by GET /daily-batch', async () => {
    renderWelcome({
      dailyBatch: {
        batch_id: '0b7e9a52-3c1d-4f2a-9a61-6f0e1c2d3a41',
        batch_date: TOKYO.localDate,
        timezone: TOKYO.tz,
        learning_language: 'en',
        cefr_level: 'B1',
        quota_limit: 20,
        presented_count: 20,
        remaining_count: 0,
      },
    });

    expect(
      await screen.findByText(
        /(daily (limit|allowance|quota)).*(reached|exhausted|used up)|no words left/i,
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /start (a )?new session/i })).toBeDisabled();
  });

  it('shows no matching content when GET /filters returns no values', async () => {
    renderWelcome({ filters: { tags: [], parts_of_speech: [] } });

    expect(
      await screen.findByText(/no (matching )?(words|content|vocabulary)/i),
    ).toBeInTheDocument();
  });

  it('shows a Problem Details load failure and recovers on retry', async () => {
    const unavailable = problem(503, 'DEPENDENCY_UNAVAILABLE', 'Decks storage is unavailable.');
    const { user } = renderWelcome({ dailyBatch: { problem: unavailable } });

    expect(await screen.findByRole('alert')).toBeInTheDocument();

    server.use(...decksHandlers(requests));
    await user.click(screen.getByRole('button', { name: /try again|retry/i }));

    const quota = await screen.findByRole('region', { name: /daily (quota|allowance)/i });
    expect(quota).toHaveTextContent(/\b15\b/);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('shows an error for a 400 INVALID_CONTEXT response from GET /sessions', async () => {
    renderWelcome({
      sessions: {
        problem: problem(
          400,
          'INVALID_CONTEXT',
          'Request context headers are missing or malformed.',
        ),
      },
    });

    expect(await screen.findByRole('alert')).toBeInTheDocument();
  });

  it('shows a POST /sessions validation problem and stays on the welcome screen', async () => {
    const { user, onSessionStarted } = renderWelcome({
      createSession: {
        problem: problem(422, 'VALIDATION_ERROR', 'Request fields failed validation.', [
          {
            field: 'filters.tags',
            code: 'unknown_tag',
            message: "Unknown tag key 'food' for the learning language.",
          },
        ]),
      },
    });

    await user.click(
      within(await screen.findByRole('group', { name: /tags/i })).getByRole('checkbox', {
        name: 'food',
      }),
    );
    await user.click(screen.getByRole('button', { name: /start (a )?new session/i }));

    expect(await screen.findByRole('alert')).toBeInTheDocument();
    expect(onSessionStarted).not.toHaveBeenCalled();
    expect(screen.getByRole('button', { name: /start (a )?new session/i })).toBeInTheDocument();
  });
});
