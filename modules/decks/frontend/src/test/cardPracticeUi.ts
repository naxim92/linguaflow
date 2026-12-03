// Accessible queries describing the card-practice screen contract (see the
// frontend README). Shared by the component and MSW integration tests.
import { screen, waitFor, within } from '@testing-library/react';
import type { UserEvent } from '@testing-library/user-event';
import { expect } from 'vitest';
import type { AssessmentOutcome } from '../api/types';
import type { TerminalKind } from './practiceFixtures';

export const answerField = () => screen.findByRole('textbox', { name: /answer|translation/i });
export const submitButton = () => screen.getByRole('button', { name: /submit|check/i });
export const querySubmitButton = () => screen.queryByRole('button', { name: /submit|check/i });
export const assessmentRegion = () => screen.findByRole('region', { name: /assessment/i });
export const queryAssessmentRegion = () => screen.queryByRole('region', { name: /assessment/i });
export const difficultyGroup = () => screen.findByRole('group', { name: /difficulty/i });
export const queryDifficultyGroup = () => screen.queryByRole('group', { name: /difficulty/i });
export const queryRetryButton = () => screen.queryByRole('button', { name: /retry|try again/i });

/** Rating control whose accessible name starts with the value, e.g. "1 (easy)". */
export function ratingButton(group: HTMLElement, value: number) {
  return within(group).getByRole('button', { name: new RegExp(`^${value}\\b`) });
}

/** Text label that must accompany each backend outcome (not color alone). */
export const OUTCOME_LABEL: Record<AssessmentOutcome, RegExp> = {
  exact: /exact|perfect/i,
  near: /\bnear\b|almost|close/i,
  incorrect: /incorrect|wrong/i,
};

/** Distinct message for each terminal `next-card` result. */
export const TERMINAL_MESSAGE: Record<TerminalKind, RegExp> = {
  session_complete: /session (is )?(complete|finished)/i,
  daily_limit_reached: /daily (limit|allowance|quota)[^.]*(reached|exhausted|used up)/i,
  no_matching_words: /no matching (words|cards)|no (words|cards) match/i,
};

const NEXT_ACTION = /next card|continue/i;

function enabledNextAction(): HTMLElement | null {
  const next = screen.queryByRole('button', { name: NEXT_ACTION });
  return next && !next.hasAttribute('disabled') ? next : null;
}

/**
 * After a confirmed rating the screen may advance on its own or offer a
 * "Next card" action; either is acceptable. Waits for one of them and uses the
 * action if the screen has not advanced yet.
 */
export async function continueAfterRating(user: UserEvent, advanced: () => boolean) {
  await waitFor(() => {
    if (!advanced() && !enabledNextAction()) throw new Error('screen has not advanced');
  });
  const next = enabledNextAction();
  if (!advanced() && next) await user.click(next);
  await waitFor(() => expect(advanced()).toBe(true));
}

/** The learner cannot move on: no enabled "Next card"/"Continue" action. */
export function expectCannotAdvance() {
  expect(enabledNextAction()).toBeNull();
}

export function expectNoSkipAction() {
  expect(screen.queryByRole('button', { name: /skip/i })).not.toBeInTheDocument();
  expect(screen.queryByRole('link', { name: /skip/i })).not.toBeInTheDocument();
}
