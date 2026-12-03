// Accessible queries describing the progress-history screen contract (see the
// frontend README). Shared by the component and MSW integration tests.
import { screen, waitFor } from '@testing-library/react';
import { expect } from 'vitest';
import type { ProgressPeriod, ProgressSummary } from '../api/types';

const PERIOD_NAME: Record<ProgressPeriod, RegExp> = {
  day: /day/i,
  week: /week/i,
  month: /month/i,
};

export const periodOption = (period: ProgressPeriod) =>
  screen.findByRole('radio', { name: PERIOD_NAME[period] });
export const summaryRegion = () => screen.findByRole('region', { name: /summary/i });

function decimal(value: number): string {
  return String(value).replace('.', '[.,]');
}

/** Success rate as a percentage; `0.625` may be shown as 62.5% or 63%. */
function percentPattern(rate: number): string {
  const percent = Math.round(rate * 1000) / 10;
  const options = new Set([decimal(percent), String(Math.round(percent))]);
  return `(${[...options].join('|')})\\s?%`;
}

/**
 * Text patterns for each backend aggregate as `label … value`. Values come
 * from the API response; the screen must not recompute them.
 */
export function summaryPatterns(summary: ProgressSummary): RegExp[] {
  const patterns = [
    new RegExp(`attempts\\D*${summary.attempts}(?!\\d)`, 'i'),
    new RegExp(`successful( attempts)?\\D*${summary.successful_attempts}(?!\\d)`, 'i'),
    new RegExp(`exact\\D*${summary.outcomes.exact}(?!\\d)`, 'i'),
    new RegExp(`near\\D*${summary.outcomes.near}(?!\\d)`, 'i'),
    new RegExp(`incorrect\\D*${summary.outcomes.incorrect}(?!\\d)`, 'i'),
  ];
  if (summary.success_rate !== null) {
    patterns.push(new RegExp(`success rate\\D*${percentPattern(summary.success_rate)}`, 'i'));
  }
  if (summary.mean_difficulty !== null) {
    patterns.push(
      new RegExp(`(mean|average) difficulty\\D*${decimal(summary.mean_difficulty)}(?!\\d)`, 'i'),
    );
  }
  return patterns;
}

export function expectSummary(region: HTMLElement, summary: ProgressSummary) {
  for (const pattern of summaryPatterns(summary)) expect(region).toHaveTextContent(pattern);
}

/** Waits until the summary region shows every aggregate of `summary`. */
export function waitForSummary(summary: ProgressSummary) {
  return waitFor(() => expectSummary(screen.getByRole('region', { name: /summary/i }), summary));
}

/** Null aggregates are shown as "not available", never as 0, NaN or "null". */
export const NOT_AVAILABLE = /—|–|n\/a|no (ratings?|data)|not (yet )?(rated|available)/i;

export function expectNoBrokenValues(region: HTMLElement) {
  expect(region).not.toHaveTextContent(/NaN|null|undefined|Infinity/);
}

export const EMPTY_HISTORY = /no (attempts|practice|activity|history)/i;
