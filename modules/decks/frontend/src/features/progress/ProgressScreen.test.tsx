// Component tests for the progress-history screen. The API is a fake
// `ProgressApi`; assertions use accessible roles, names and visible text.
// Every aggregate is rendered from the backend summary, never recomputed.
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi, type Mocked } from 'vitest';
import type { ProgressApi } from '../../api/client';
import { DecksApiError } from '../../api/errors';
import type { ProgressSummary } from '../../api/types';
import { problem } from '../../test/fixtures';
import { emptyProgress, progressByPeriod, unratedDayProgress } from '../../test/practiceFixtures';
import {
  EMPTY_HISTORY,
  NOT_AVAILABLE,
  expectNoBrokenValues,
  expectSummary,
  periodOption,
  waitForSummary,
  summaryPatterns,
  summaryRegion,
} from '../../test/progressUi';
import { ProgressScreen } from './ProgressScreen';

function fakeApi(getProgress?: Mocked<ProgressApi>['getProgress']): Mocked<ProgressApi> {
  return {
    getProgress:
      getProgress ??
      vi
        .fn<ProgressApi['getProgress']>()
        .mockImplementation(async (period) => progressByPeriod[period]),
  };
}

function renderProgress(api: Mocked<ProgressApi> = fakeApi()) {
  const user = userEvent.setup();
  render(<ProgressScreen api={api} />);
  return { api, user };
}

const unavailable = () =>
  new DecksApiError(503, problem(503, 'DEPENDENCY_UNAVAILABLE', 'Decks storage is unavailable.'));

function onlyResolve(summary: ProgressSummary) {
  return vi.fn<ProgressApi['getProgress']>().mockResolvedValue(summary);
}

describe('ProgressScreen', () => {
  it('announces loading while the summary is pending', async () => {
    renderProgress(fakeApi(vi.fn(() => new Promise<never>(() => {}))));

    expect(await screen.findByRole('status')).toHaveTextContent(/loading/i);
  });

  it('offers day, week and month views and starts with day', async () => {
    const { api } = renderProgress();

    expect(await periodOption('day')).toBeChecked();
    expect(await periodOption('week')).not.toBeChecked();
    expect(await periodOption('month')).not.toBeChecked();
    await waitFor(() => expect(api.getProgress).toHaveBeenCalledWith('day'));
    expect(api.getProgress).toHaveBeenCalledTimes(1);
  });

  it('shows attempts, successful attempts, outcomes, success rate and mean difficulty from the API', async () => {
    renderProgress();

    const region = await summaryRegion();
    await waitFor(() => expectSummary(region, progressByPeriod.day));
    expect(region).toHaveTextContent(/75\s?%/);
  });

  it('requests and shows the week and month summaries when the learner selects them', async () => {
    const { api, user } = renderProgress();
    await waitForSummary(progressByPeriod.day);

    await user.click(await periodOption('week'));
    await waitFor(() => expect(api.getProgress).toHaveBeenLastCalledWith('week'));
    expect(await periodOption('week')).toBeChecked();
    await waitForSummary(progressByPeriod.week);
    expect(await summaryRegion()).not.toHaveTextContent(summaryPatterns(progressByPeriod.day)[0]!);

    await user.click(await periodOption('month'));
    await waitFor(() => expect(api.getProgress).toHaveBeenLastCalledWith('month'));
    expect(await periodOption('month')).toBeChecked();
    expect(await periodOption('day')).not.toBeChecked();
    await waitForSummary(progressByPeriod.month);
  });

  it('shows empty history with null success rate and mean difficulty', async () => {
    renderProgress(fakeApi(onlyResolve(emptyProgress('day'))));

    expect(await screen.findByText(EMPTY_HISTORY)).toBeInTheDocument();
    const region = screen.queryByRole('region', { name: /summary/i });
    if (region) {
      expectNoBrokenValues(region);
      expect(region).not.toHaveTextContent(/\d\s?%/);
    }
  });

  it('shows a null mean difficulty as not available while other aggregates render', async () => {
    renderProgress(fakeApi(onlyResolve(unratedDayProgress)));

    const region = await summaryRegion();
    await waitFor(() => expectSummary(region, unratedDayProgress));
    expect(region).toHaveTextContent(/(mean|average) difficulty/i);
    expect(region).toHaveTextContent(NOT_AVAILABLE);
    expectNoBrokenValues(region);
  });

  it('shows a null success rate as not available, not as 0%', async () => {
    renderProgress(
      fakeApi(onlyResolve({ ...unratedDayProgress, success_rate: null, mean_difficulty: 4.5 })),
    );

    const region = await summaryRegion();
    await waitFor(() => expect(region).toHaveTextContent(/(mean|average) difficulty\D*4[.,]5/i));
    expect(region).toHaveTextContent(/success rate/i);
    expect(region).toHaveTextContent(NOT_AVAILABLE);
    expect(region).not.toHaveTextContent(/\d\s?%/);
    expectNoBrokenValues(region);
  });

  it('shows a retryable error and reloads the selected period', async () => {
    const getProgress = vi
      .fn<ProgressApi['getProgress']>()
      .mockRejectedValueOnce(unavailable())
      .mockImplementation(async (period) => progressByPeriod[period]);
    const { user } = renderProgress(fakeApi(getProgress));

    expect(await screen.findByRole('alert')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /retry|try again/i }));

    await waitForSummary(progressByPeriod.day);
    expect(getProgress).toHaveBeenCalledTimes(2);
    expect(getProgress).toHaveBeenLastCalledWith('day');
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('retries the newly selected period after its request fails', async () => {
    const getProgress = vi
      .fn<ProgressApi['getProgress']>()
      .mockResolvedValueOnce(progressByPeriod.day)
      .mockRejectedValueOnce(unavailable())
      .mockImplementation(async (period) => progressByPeriod[period]);
    const { user } = renderProgress(fakeApi(getProgress));
    await waitForSummary(progressByPeriod.day);

    await user.click(await periodOption('week'));
    expect(await screen.findByRole('alert')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /retry|try again/i }));

    await waitForSummary(progressByPeriod.week);
    expect(getProgress.mock.calls.map(([period]) => period)).toEqual(['day', 'week', 'week']);
  });
});
