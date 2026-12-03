// Component tests for the card-practice screen. The API is a fake
// `CardPracticeApi`; assertions use accessible roles, names and visible text.
// The backend is authoritative for outcome, canonical answer and session
// state: the fake returns them and the screen must render them as given.
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi, type Mocked } from 'vitest';
import type { CardPracticeApi } from '../../api/client';
import { DecksApiError } from '../../api/errors';
import type { AssessmentOutcome, NextCardResult } from '../../api/types';
import {
  answerField,
  assessmentRegion,
  continueAfterRating,
  difficultyGroup,
  expectCannotAdvance,
  expectNoSkipAction,
  OUTCOME_LABEL,
  queryAssessmentRegion,
  queryDifficultyGroup,
  queryRetryButton,
  querySubmitButton,
  ratingButton,
  submitButton,
  TERMINAL_MESSAGE,
} from '../../test/cardPracticeUi';
import { problem } from '../../test/fixtures';
import {
  CANONICAL,
  CAT_CARD_ID,
  DOG_CARD_ID,
  PRACTICE_SESSION_ID,
  assessment,
  card,
  catCard,
  dogCard,
  nextCard,
  practiceSession,
  rating,
  terminal,
  type TerminalKind,
} from '../../test/practiceFixtures';
import { CardPracticeScreen } from './CardPracticeScreen';

const CANONICAL_BY_CARD: Record<string, string> = {
  [CAT_CARD_ID]: CANONICAL.cat,
  [DOG_CARD_ID]: CANONICAL.dog,
};

const unavailable = () =>
  new DecksApiError(
    503,
    problem(503, 'DEPENDENCY_UNAVAILABLE', 'Decks storage is unavailable; nothing was saved.'),
  );

function reserveSequence(...results: NextCardResult[]) {
  const fn = vi.fn<CardPracticeApi['reserveNextCard']>();
  for (const result of results) fn.mockResolvedValueOnce(result);
  return fn.mockResolvedValue(terminal('session_complete'));
}

function fakeApi(
  overrides: Partial<Mocked<CardPracticeApi>> = {},
  outcome: AssessmentOutcome = 'exact',
): Mocked<CardPracticeApi> {
  return {
    getSession: vi.fn<CardPracticeApi['getSession']>().mockResolvedValue(practiceSession(null)),
    reserveNextCard: reserveSequence(nextCard(catCard, 4), nextCard(dogCard, 5)),
    submitAnswer: vi
      .fn<CardPracticeApi['submitAnswer']>()
      .mockImplementation(async (cardId, request) =>
        assessment(cardId, request.answer, outcome, CANONICAL_BY_CARD[cardId] ?? '?'),
      ),
    setCardRating: vi
      .fn<CardPracticeApi['setCardRating']>()
      .mockImplementation(async (cardId, request) => rating(cardId, request.value)),
    ...overrides,
  };
}

function renderPractice(api: Mocked<CardPracticeApi> = fakeApi()) {
  const user = userEvent.setup();
  render(<CardPracticeScreen api={api} sessionId={PRACTICE_SESSION_ID} />);
  return { api, user };
}

async function answer(user: ReturnType<typeof userEvent.setup>, text: string) {
  await user.type(await answerField(), text);
  await user.click(submitButton());
}

async function rate(user: ReturnType<typeof userEvent.setup>, value: number) {
  await user.click(ratingButton(await difficultyGroup(), value));
}

const pending = () => new Promise<never>(() => {});

describe('CardPracticeScreen — entering a session', () => {
  it('announces loading while the session is being fetched', async () => {
    renderPractice(fakeApi({ getSession: vi.fn(pending) }));

    expect(await screen.findByRole('status')).toHaveTextContent(/loading/i);
  });

  it('fetches the session, then reserves a card when there is no current card', async () => {
    const { api } = renderPractice();

    expect(await screen.findByText('cat')).toBeInTheDocument();
    expect(api.getSession).toHaveBeenCalledWith(PRACTICE_SESSION_ID);
    expect(api.reserveNextCard).toHaveBeenCalledTimes(1);
    expect(api.reserveNextCard).toHaveBeenCalledWith(PRACTICE_SESSION_ID);
    expect(api.getSession.mock.invocationCallOrder[0]).toBeLessThan(
      api.reserveNextCard.mock.invocationCallOrder[0]!,
    );
  });

  it('resumes an awaiting-answer current card without reserving another card', async () => {
    const { api } = renderPractice(
      fakeApi({
        getSession: vi
          .fn<CardPracticeApi['getSession']>()
          .mockResolvedValue(practiceSession(dogCard)),
      }),
    );

    expect(await screen.findByText('dog')).toBeInTheDocument();
    expect(await answerField()).toHaveValue('');
    expect(api.reserveNextCard).not.toHaveBeenCalled();
  });

  it('resumes an assessed but unrated card at the rating step without a second answer', async () => {
    const { api, user } = renderPractice(
      fakeApi({
        getSession: vi
          .fn<CardPracticeApi['getSession']>()
          .mockResolvedValue(practiceSession(card(CAT_CARD_ID, 'cat', 'assessed'))),
        reserveNextCard: reserveSequence(nextCard(dogCard, 5)),
      }),
    );

    const group = await difficultyGroup();
    expect(querySubmitButton()).not.toBeInTheDocument();
    expect(api.reserveNextCard).not.toHaveBeenCalled();

    await user.click(ratingButton(group, 4));
    await waitFor(() => expect(api.setCardRating).toHaveBeenCalledWith(CAT_CARD_ID, { value: 4 }));
    await continueAfterRating(user, () => screen.queryByText('dog') !== null);

    expect(api.submitAnswer).not.toHaveBeenCalled();
    expect(api.reserveNextCard).toHaveBeenCalledTimes(1);
  });

  it('shows a retryable error when the session cannot be loaded', async () => {
    const getSession = vi
      .fn<CardPracticeApi['getSession']>()
      .mockRejectedValueOnce(unavailable())
      .mockResolvedValue(practiceSession(catCard));
    const { user } = renderPractice(fakeApi({ getSession }));

    expect(await screen.findByRole('alert')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /retry|try again/i }));

    expect(await screen.findByText('cat')).toBeInTheDocument();
    expect(getSession).toHaveBeenCalledTimes(2);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('re-reads the session after an unconfirmed next-card reservation instead of reserving again', async () => {
    const getSession = vi
      .fn<CardPracticeApi['getSession']>()
      .mockResolvedValueOnce(practiceSession(null))
      // The lost reservation did happen: the card is now the session's current card.
      .mockResolvedValue(practiceSession(catCard));
    const reserveNextCard = vi
      .fn<CardPracticeApi['reserveNextCard']>()
      .mockRejectedValueOnce(unavailable())
      .mockResolvedValue(nextCard(dogCard, 5));
    const { user } = renderPractice(fakeApi({ getSession, reserveNextCard }));

    expect(await screen.findByRole('alert')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /retry|try again/i }));

    expect(await screen.findByText('cat')).toBeInTheDocument();
    expect(getSession).toHaveBeenCalledTimes(2);
    expect(reserveNextCard).toHaveBeenCalledTimes(1);
    expect(screen.queryByText('dog')).not.toBeInTheDocument();
  });
});

describe('CardPracticeScreen — answering', () => {
  it('renders an awaiting-answer card with a labelled answer field and no answer or skip shown', async () => {
    renderPractice();

    expect(await screen.findByText('cat')).toBeInTheDocument();
    expect(await answerField()).toBeEnabled();
    expect(submitButton()).toBeInTheDocument();
    expect(screen.queryByText(CANONICAL.cat)).not.toBeInTheDocument();
    expect(queryAssessmentRegion()).not.toBeInTheDocument();
    expect(queryDifficultyGroup()).not.toBeInTheDocument();
    expectNoSkipAction();
  });

  it('submits exactly what the learner typed, including case, spaces and punctuation', async () => {
    const { api, user } = renderPractice();

    await answer(user, '  Кошка, ');

    await waitFor(() => expect(api.submitAnswer).toHaveBeenCalledTimes(1));
    const [cardId, request, idempotencyKey] = api.submitAnswer.mock.calls[0]!;
    expect(cardId).toBe(CAT_CARD_ID);
    expect(request).toEqual({ answer: '  Кошка, ' });
    expect(typeof idempotencyKey).toBe('string');
    expect(idempotencyKey.length).toBeGreaterThan(0);
    expect(idempotencyKey.length).toBeLessThanOrEqual(200);
  });

  it.each<[AssessmentOutcome, string]>([
    ['exact', CANONICAL.cat],
    ['near', 'кошк'],
    ['incorrect', 'собака'],
  ])(
    'shows the backend %s assessment as text with the canonical answer',
    async (outcome, typed) => {
      const { user } = renderPractice(fakeApi({}, outcome));

      await answer(user, typed);

      const region = await assessmentRegion();
      expect(region).toHaveTextContent(OUTCOME_LABEL[outcome]);
      for (const other of Object.keys(OUTCOME_LABEL) as AssessmentOutcome[]) {
        if (other !== outcome) expect(region).not.toHaveTextContent(OUTCOME_LABEL[other]);
      }
      expect(within(region).getByText(CANONICAL.cat, { exact: false })).toBeInTheDocument();
    },
  );

  it('renders the backend outcome rather than comparing the answer itself', async () => {
    // Even a string equal to the canonical answer is shown as the backend judged it.
    const { user } = renderPractice(fakeApi({}, 'incorrect'));

    await answer(user, CANONICAL.cat);

    const region = await assessmentRegion();
    expect(region).toHaveTextContent(OUTCOME_LABEL.incorrect);
    expect(region).not.toHaveTextContent(OUTCOME_LABEL.exact);
  });

  it('prevents a duplicate submission while the answer is being saved', async () => {
    const { api, user } = renderPractice(
      fakeApi({ submitAnswer: vi.fn<CardPracticeApi['submitAnswer']>(pending) }),
    );

    await answer(user, 'кошка');

    await waitFor(() => expect(submitButton()).toBeDisabled());
    expect(api.submitAnswer).toHaveBeenCalledTimes(1);
  });

  it('keeps an unconfirmed answer and retries it with the same idempotency key and payload', async () => {
    const submitAnswer = vi
      .fn<CardPracticeApi['submitAnswer']>()
      .mockRejectedValueOnce(unavailable())
      .mockImplementation(async (cardId, request) =>
        assessment(cardId, request.answer, 'exact', CANONICAL.cat),
      );
    const { user } = renderPractice(fakeApi({ submitAnswer }));

    await answer(user, 'кошка ');

    expect(await screen.findByRole('alert')).toBeInTheDocument();
    expect(await answerField()).toHaveValue('кошка ');
    expect(queryAssessmentRegion()).not.toBeInTheDocument();
    expect(queryDifficultyGroup()).not.toBeInTheDocument();

    await user.click(queryRetryButton() ?? submitButton());

    expect(await assessmentRegion()).toHaveTextContent(OUTCOME_LABEL.exact);
    expect(submitAnswer).toHaveBeenCalledTimes(2);
    expect(submitAnswer.mock.calls[1]).toEqual(submitAnswer.mock.calls[0]);
    expect(submitAnswer.mock.calls[0]).toEqual([
      CAT_CARD_ID,
      { answer: 'кошка ' },
      expect.any(String),
    ]);
  });
});

describe('CardPracticeScreen — rating and advancing', () => {
  it('requires a 1–5 difficulty rating after the assessment and offers no skip', async () => {
    const { api, user } = renderPractice();

    await answer(user, 'кошка');
    await assessmentRegion();

    const group = await difficultyGroup();
    for (const value of [1, 2, 3, 4, 5]) {
      expect(ratingButton(group, value)).toBeEnabled();
    }
    expectCannotAdvance();
    expectNoSkipAction();
    expect(api.reserveNextCard).toHaveBeenCalledTimes(1);
  });

  it('advances to the next card only after the rating is saved, without repeating the canonical answer', async () => {
    const { api, user } = renderPractice();

    await answer(user, 'кошка');
    expect(await assessmentRegion()).toHaveTextContent(CANONICAL.cat);
    await rate(user, 2);

    await waitFor(() => expect(api.setCardRating).toHaveBeenCalledWith(CAT_CARD_ID, { value: 2 }));
    await continueAfterRating(user, () => screen.queryByText('dog') !== null);

    expect(api.reserveNextCard).toHaveBeenCalledTimes(2);
    expect(api.setCardRating.mock.invocationCallOrder[0]).toBeLessThan(
      api.reserveNextCard.mock.invocationCallOrder[1]!,
    );
    expect(await answerField()).toHaveValue('');
    expect(screen.queryByText(CANONICAL.cat, { exact: false })).not.toBeInTheDocument();
    expect(queryAssessmentRegion()).not.toBeInTheDocument();

    await answer(user, 'собака');
    await waitFor(() => expect(api.submitAnswer).toHaveBeenCalledTimes(2));
    const [firstKey, secondKey] = api.submitAnswer.mock.calls.map((call) => call[2]);
    expect(api.submitAnswer.mock.calls[1]?.[0]).toBe(DOG_CARD_ID);
    expect(secondKey).not.toBe(firstKey);
  });

  it('keeps the rating step when the rating is not confirmed and retries the same value', async () => {
    const setCardRating = vi
      .fn<CardPracticeApi['setCardRating']>()
      .mockRejectedValueOnce(unavailable())
      .mockImplementation(async (cardId, request) => rating(cardId, request.value));
    const { api, user } = renderPractice(fakeApi({ setCardRating }));

    await answer(user, 'кошка');
    await rate(user, 5);

    expect(await screen.findByRole('alert')).toBeInTheDocument();
    expect(await difficultyGroup()).toBeInTheDocument();
    expect(await assessmentRegion()).toHaveTextContent(CANONICAL.cat);
    expectCannotAdvance();
    expect(api.reserveNextCard).toHaveBeenCalledTimes(1);

    await user.click(queryRetryButton() ?? ratingButton(await difficultyGroup(), 5));
    await waitFor(() => expect(setCardRating).toHaveBeenCalledTimes(2));
    expect(setCardRating.mock.calls[1]).toEqual([CAT_CARD_ID, { value: 5 }]);

    await continueAfterRating(user, () => screen.queryByText('dog') !== null);
    expect(api.reserveNextCard).toHaveBeenCalledTimes(2);
  });
});

describe('CardPracticeScreen — terminal results', () => {
  const kinds: TerminalKind[] = ['session_complete', 'daily_limit_reached', 'no_matching_words'];

  it.each(kinds)('shows a distinct %s result when entering the session', async (kind) => {
    renderPractice(fakeApi({ reserveNextCard: reserveSequence(terminal(kind)) }));

    expect(await screen.findByText(TERMINAL_MESSAGE[kind])).toBeInTheDocument();
    for (const other of kinds) {
      if (other !== kind)
        expect(screen.queryByText(TERMINAL_MESSAGE[other])).not.toBeInTheDocument();
    }
    expect(screen.queryByRole('textbox', { name: /answer|translation/i })).not.toBeInTheDocument();
    expect(queryDifficultyGroup()).not.toBeInTheDocument();
  });

  it('shows the session-complete result after the last card is rated', async () => {
    const { user } = renderPractice(
      fakeApi({
        reserveNextCard: reserveSequence(nextCard(catCard, 4), terminal('session_complete')),
      }),
    );

    await answer(user, 'кошка');
    await rate(user, 1);
    await continueAfterRating(
      user,
      () => screen.queryByText(TERMINAL_MESSAGE.session_complete) !== null,
    );

    expect(screen.queryByText(CANONICAL.cat, { exact: false })).not.toBeInTheDocument();
  });
});
