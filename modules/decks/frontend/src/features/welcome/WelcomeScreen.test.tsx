// Component tests for the practice-start (welcome) screen. The API is a fake
// `DecksApi`; assertions use accessible roles, names and visible text only.
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi, type Mocked } from 'vitest';
import type { DecksApi } from '../../api/client';
import { DecksApiError } from '../../api/errors';
import type { SessionFilters, SessionSummary } from '../../api/types';
import {
  CREATED_SESSION_ID,
  FOOD_SESSION_ID,
  availableFilters,
  completeSession,
  createdSession,
  dailyBatch,
  exhaustedDailyBatch,
  learnerContext,
  noAvailableFilters,
  normalizeFilters,
  problem,
  todaysSessions,
} from '../../test/fixtures';
import { WelcomeScreen } from './WelcomeScreen';

/** Like `GET /sessions`: honors the optional status filter. */
function listSessionsFrom(sessions: SessionSummary[]) {
  return vi
    .fn<DecksApi['listSessions']>()
    .mockImplementation(async (query) =>
      query?.status ? sessions.filter((s) => s.status === query.status) : sessions,
    );
}

function fakeApi(overrides: Partial<Mocked<DecksApi>> = {}): Mocked<DecksApi> {
  return {
    getDailyBatch: vi.fn<DecksApi['getDailyBatch']>().mockResolvedValue(dailyBatch),
    getAvailableFilters: vi
      .fn<DecksApi['getAvailableFilters']>()
      .mockResolvedValue(availableFilters),
    listSessions: listSessionsFrom(todaysSessions),
    createSession: vi
      .fn<DecksApi['createSession']>()
      .mockImplementation(async (filters: SessionFilters) => createdSession(filters)),
    ...overrides,
  };
}

function renderWelcome(api: Mocked<DecksApi> = fakeApi()) {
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
  return { api, user, onSessionStarted, onResumeSession };
}

const startButton = () => screen.findByRole('button', { name: /start (a )?new session/i });
const unfinishedSessions = () => screen.findByRole('list', { name: /unfinished sessions/i });

describe('WelcomeScreen', () => {
  it('announces loading while the screen data is pending', async () => {
    const pending = () => new Promise<never>(() => {});
    renderWelcome(
      fakeApi({
        getDailyBatch: vi.fn(pending),
        getAvailableFilters: vi.fn(pending),
        listSessions: vi.fn(pending),
      }),
    );

    expect(await screen.findByRole('status')).toHaveTextContent(/loading/i);
  });

  it('shows the learning context from the global learner context', async () => {
    renderWelcome();

    const context = await screen.findByRole('region', { name: /learning context/i });
    expect(context).toHaveTextContent(/\ben\b|english/i);
    expect(context).toHaveTextContent(/ru-RU|russian/i);
    expect(context).toHaveTextContent(/\bB1\b/);
  });

  it('shows the daily word allowance used, remaining and limit', async () => {
    const { api } = renderWelcome();

    const quota = await screen.findByRole('region', { name: /daily (quota|allowance)/i });
    expect(quota).toHaveTextContent(/\b5\b/);
    expect(quota).toHaveTextContent(/\b15\b/);
    expect(quota).toHaveTextContent(/\b20\b/);
    expect(api.getDailyBatch).toHaveBeenCalled();
  });

  it('renders the available tags and parts of speech as optional, unselected filters', async () => {
    renderWelcome();

    const tags = await screen.findByRole('group', { name: /tags/i });
    const partsOfSpeech = await screen.findByRole('group', { name: /parts? of speech/i });
    for (const name of ['food', 'travel']) {
      expect(within(tags).getByRole('checkbox', { name })).not.toBeChecked();
    }
    for (const name of ['noun', 'verb']) {
      expect(within(partsOfSpeech).getByRole('checkbox', { name })).not.toBeChecked();
    }
  });

  it("lists today's unfinished sessions with a resume action and hides finished ones", async () => {
    renderWelcome();

    const list = await unfinishedSessions();
    const items = within(list).getAllByRole('listitem');
    expect(items).toHaveLength(2);
    expect(within(list).getAllByRole('button', { name: /resume/i })).toHaveLength(2);
    expect(list).toHaveTextContent(/food/);
    expect(list).toHaveTextContent(/verb/);
    // The complete session is the only one filtered by 'travel'.
    expect(list).not.toHaveTextContent(/travel/);
  });

  it('resumes the chosen unfinished session without creating a new one', async () => {
    const { api, user, onResumeSession, onSessionStarted } = renderWelcome();

    const list = await unfinishedSessions();
    const foodItem = within(list)
      .getAllByRole('listitem')
      .find((item) => /food/.test(item.textContent ?? ''));
    expect(foodItem).toBeDefined();
    await user.click(within(foodItem!).getByRole('button', { name: /resume/i }));

    expect(onResumeSession).toHaveBeenCalledTimes(1);
    expect(onResumeSession).toHaveBeenCalledWith(expect.objectContaining({ id: FOOD_SESSION_ID }));
    expect(api.createSession).not.toHaveBeenCalled();
    expect(onSessionStarted).not.toHaveBeenCalled();
  });

  it('starts an unfiltered session when no filter is selected', async () => {
    const { api, user, onSessionStarted } = renderWelcome();

    await user.click(await startButton());

    await waitFor(() => expect(api.createSession).toHaveBeenCalledTimes(1));
    expect(normalizeFilters(api.createSession.mock.calls[0]?.[0])).toEqual({
      tags: [],
      parts_of_speech: [],
    });
    await waitFor(() =>
      expect(onSessionStarted).toHaveBeenCalledWith(
        expect.objectContaining({ id: CREATED_SESSION_ID, status: 'active' }),
      ),
    );
  });

  it('starts a session with the selected tag and part-of-speech filters', async () => {
    const { api, user, onSessionStarted } = renderWelcome();

    await user.click(
      within(await screen.findByRole('group', { name: /tags/i })).getByRole('checkbox', {
        name: 'travel',
      }),
    );
    await user.click(
      within(await screen.findByRole('group', { name: /parts? of speech/i })).getByRole(
        'checkbox',
        { name: 'noun' },
      ),
    );
    await user.click(await startButton());

    await waitFor(() => expect(api.createSession).toHaveBeenCalledTimes(1));
    expect(normalizeFilters(api.createSession.mock.calls[0]?.[0])).toEqual({
      tags: ['travel'],
      parts_of_speech: ['noun'],
    });
    await waitFor(() =>
      expect(onSessionStarted).toHaveBeenCalledWith(
        expect.objectContaining({
          id: CREATED_SESSION_ID,
          filters: { tags: ['travel'], parts_of_speech: ['noun'] },
        }),
      ),
    );
  });

  it('says when there are no unfinished sessions and still offers a new session', async () => {
    renderWelcome(fakeApi({ listSessions: listSessionsFrom([completeSession]) }));

    expect(await screen.findByText(/no unfinished sessions/i)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /resume/i })).not.toBeInTheDocument();
    expect(await startButton()).toBeEnabled();
  });

  it('explains an exhausted daily allowance and does not start a new session', async () => {
    const { api, user } = renderWelcome(
      fakeApi({ getDailyBatch: vi.fn().mockResolvedValue(exhaustedDailyBatch) }),
    );

    expect(
      await screen.findByText(
        /(daily (limit|allowance|quota)).*(reached|exhausted|used up)|no words left/i,
      ),
    ).toBeInTheDocument();
    const start = await startButton();
    expect(start).toBeDisabled();
    await user.click(start);
    expect(api.createSession).not.toHaveBeenCalled();
  });

  it('explains when no practice content matches the current learning context', async () => {
    renderWelcome(fakeApi({ getAvailableFilters: vi.fn().mockResolvedValue(noAvailableFilters) }));

    expect(
      await screen.findByText(/no (matching )?(words|content|vocabulary)/i),
    ).toBeInTheDocument();
    expect(screen.queryByRole('checkbox')).not.toBeInTheDocument();
  });

  it('shows a load error with a retry action that reloads the screen', async () => {
    const getDailyBatch = vi
      .fn<DecksApi['getDailyBatch']>()
      .mockRejectedValueOnce(
        new DecksApiError(
          503,
          problem(503, 'DEPENDENCY_UNAVAILABLE', 'Decks storage is unavailable.'),
        ),
      )
      .mockResolvedValue(dailyBatch);
    const { user } = renderWelcome(fakeApi({ getDailyBatch }));

    expect(await screen.findByRole('alert')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /try again|retry/i }));

    const quota = await screen.findByRole('region', { name: /daily (quota|allowance)/i });
    expect(quota).toHaveTextContent(/\b15\b/);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('shows an error when starting a session fails and does not leave the screen', async () => {
    const createSession = vi
      .fn<DecksApi['createSession']>()
      .mockRejectedValue(
        new DecksApiError(
          503,
          problem(503, 'DEPENDENCY_UNAVAILABLE', 'Decks storage is unavailable.'),
        ),
      );
    const { user, onSessionStarted } = renderWelcome(fakeApi({ createSession }));

    await user.click(await startButton());

    expect(await screen.findByRole('alert')).toBeInTheDocument();
    expect(onSessionStarted).not.toHaveBeenCalled();
    expect(await startButton()).toBeInTheDocument();
  });
});
