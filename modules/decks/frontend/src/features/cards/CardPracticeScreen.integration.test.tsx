// Integration tests: the card-practice screen with the real Decks HTTP
// adapter. HTTP is intercepted at the network boundary by MSW; the browser
// timezone comes from the process TZ and the clock is fixed so the local date
// differs from the UTC date.
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { createDecksApi } from '../../api/client';
import { DecksApiError } from '../../api/errors';
import {
  answerField,
  assessmentRegion,
  continueAfterRating,
  difficultyGroup,
  OUTCOME_LABEL,
  queryRetryButton,
  ratingButton,
  submitButton,
  TERMINAL_MESSAGE,
} from '../../test/cardPracticeUi';
import { learnerContext, problem } from '../../test/fixtures';
import { TEST_API_BASE_URL, type RecordedRequest } from '../../test/msw/decksHandlers';
import { cardPracticeHandlers, type CardPracticeScript } from '../../test/msw/practiceHandlers';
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
} from '../../test/practiceFixtures';
import { CardPracticeScreen } from './CardPracticeScreen';

const server = setupServer();
const originalTz = process.env.TZ;
let requests: RecordedRequest[];

// 2026-03-10T22:30Z is already 2026-03-11 in Tokyo.
const TOKYO = { tz: 'Asia/Tokyo', now: '2026-03-10T22:30:00Z', localDate: '2026-03-11' };

const SESSION_PATH = `/sessions/${PRACTICE_SESSION_ID}`;
const NEXT_CARD_PATH = `${SESSION_PATH}/next-card`;
const answerPath = (cardId: string) => `/cards/${cardId}/answer`;
const ratingPath = (cardId: string) => `/cards/${cardId}/rating`;

const unavailable = problem(
  503,
  'DEPENDENCY_UNAVAILABLE',
  'Decks storage is unavailable; nothing was saved.',
);

function renderPractice(script: CardPracticeScript) {
  server.use(...cardPracticeHandlers(requests, script));
  const api = createDecksApi({ baseUrl: TEST_API_BASE_URL, learnerContext });
  const user = userEvent.setup();
  render(<CardPracticeScreen api={api} sessionId={PRACTICE_SESSION_ID} />);
  return { user };
}

function requestsTo(method: string, path: string) {
  return requests.filter((r) => r.method === method && r.path === path);
}

function sequence() {
  return requests.map((r) => `${r.method} ${r.path}`);
}

function expectContextHeaders(request: RecordedRequest) {
  expect(request.headers).toMatchObject({
    'x-user-id': learnerContext.userId,
    'x-learning-language': learnerContext.learningLanguage,
    'x-interface-locale': learnerContext.interfaceLocale,
    'x-cefr-level': learnerContext.cefrLevel,
    'x-device-timezone': TOKYO.tz,
    'x-local-date': TOKYO.localDate,
  });
}

async function answer(user: ReturnType<typeof userEvent.setup>, text: string) {
  await user.type(await answerField(), text);
  await user.click(submitButton());
}

beforeAll(() => server.listen({ onUnhandledFrame: 'error' }));
beforeEach(() => {
  requests = [];
  vi.useFakeTimers({ toFake: ['Date'] });
  process.env.TZ = TOKYO.tz;
  vi.setSystemTime(new Date(TOKYO.now));
});
afterEach(() => {
  server.resetHandlers();
  vi.useRealTimers();
  process.env.TZ = originalTz;
});
afterAll(() => server.close());

describe('CardPracticeScreen with the Decks HTTP API', () => {
  it('runs prompt → answer → assessment → rating → next card over HTTP with context headers', async () => {
    const { user } = renderPractice({
      getSession: [practiceSession(null)],
      nextCard: [nextCard(catCard, 4), nextCard(dogCard, 5)],
      answer: [assessment(CAT_CARD_ID, ' Кошка!', 'near', CANONICAL.cat)],
      rating: [rating(CAT_CARD_ID, 3)],
    });

    expect(await screen.findByText('cat')).toBeInTheDocument();
    await answer(user, ' Кошка!');

    const region = await assessmentRegion();
    expect(region).toHaveTextContent(OUTCOME_LABEL.near);
    expect(region).toHaveTextContent(CANONICAL.cat);

    await user.click(ratingButton(await difficultyGroup(), 3));
    await continueAfterRating(user, () => screen.queryByText('dog') !== null);

    expect(sequence()).toEqual([
      `GET ${SESSION_PATH}`,
      `POST ${NEXT_CARD_PATH}`,
      `POST ${answerPath(CAT_CARD_ID)}`,
      `PUT ${ratingPath(CAT_CARD_ID)}`,
      `POST ${NEXT_CARD_PATH}`,
    ]);
    for (const request of requests) expectContextHeaders(request);

    const [post] = requestsTo('POST', answerPath(CAT_CARD_ID));
    expect(post?.headers['content-type']).toMatch(/^application\/json/);
    expect(post?.body).toEqual({ answer: ' Кошка!' });
    expect(post?.headers['idempotency-key']).toMatch(/^.{1,200}$/);

    const [put] = requestsTo('PUT', ratingPath(CAT_CARD_ID));
    expect(put?.headers['content-type']).toMatch(/^application\/json/);
    expect(put?.body).toEqual({ value: 3 });
  });

  it('displays an awaiting-answer current card from GET /sessions/{id} without POST next-card', async () => {
    renderPractice({ getSession: [practiceSession(dogCard)] });

    expect(await screen.findByText('dog')).toBeInTheDocument();
    expect(await answerField()).toBeEnabled();
    expect(requestsTo('POST', NEXT_CARD_PATH)).toHaveLength(0);
  });

  it('finishes rating an assessed current card without a second POST answer', async () => {
    const { user } = renderPractice({
      getSession: [practiceSession(card(CAT_CARD_ID, 'cat', 'assessed'))],
      rating: [rating(CAT_CARD_ID, 4)],
      nextCard: [nextCard(dogCard, 5)],
    });

    await user.click(ratingButton(await difficultyGroup(), 4));
    await continueAfterRating(user, () => screen.queryByText('dog') !== null);

    expect(requestsTo('PUT', ratingPath(CAT_CARD_ID))[0]?.body).toEqual({ value: 4 });
    expect(requests.some((r) => r.path.endsWith('/answer'))).toBe(false);
  });

  it('retries an unconfirmed answer with the same Idempotency-Key and identical body', async () => {
    const { user } = renderPractice({
      getSession: [practiceSession(catCard)],
      answer: [{ problem: unavailable }, assessment(CAT_CARD_ID, 'кошка', 'exact', CANONICAL.cat)],
    });

    await answer(user, 'кошка');
    expect(await screen.findByRole('alert')).toBeInTheDocument();
    expect(await answerField()).toHaveValue('кошка');

    await user.click(queryRetryButton() ?? submitButton());
    expect(await assessmentRegion()).toHaveTextContent(OUTCOME_LABEL.exact);

    const posts = requestsTo('POST', answerPath(CAT_CARD_ID));
    expect(posts).toHaveLength(2);
    expect(posts[0]?.headers['idempotency-key']).toBeTruthy();
    expect(posts[1]?.headers['idempotency-key']).toBe(posts[0]?.headers['idempotency-key']);
    expect(posts[1]?.body).toEqual(posts[0]?.body);
    expect(posts[0]?.body).toEqual({ answer: 'кошка' });
  });

  it('retries an answer after a dropped connection with the same Idempotency-Key', async () => {
    const { user } = renderPractice({
      getSession: [practiceSession(catCard)],
      answer: [{ networkError: true }, assessment(CAT_CARD_ID, 'кот', 'incorrect', CANONICAL.cat)],
    });

    await answer(user, 'кот');
    expect(await screen.findByRole('alert')).toBeInTheDocument();
    await user.click(queryRetryButton() ?? submitButton());

    expect(await assessmentRegion()).toHaveTextContent(OUTCOME_LABEL.incorrect);
    const [first, second] = requestsTo('POST', answerPath(CAT_CARD_ID));
    expect(second?.headers['idempotency-key']).toBe(first?.headers['idempotency-key']);
    expect(second?.body).toEqual({ answer: 'кот' });
  });

  it('reads the session again after an uncertain next-card response before reserving again', async () => {
    const { user } = renderPractice({
      // The reservation went through but its response was lost.
      getSession: [practiceSession(null), practiceSession(catCard)],
      nextCard: [{ networkError: true }, nextCard(dogCard, 5)],
    });

    expect(await screen.findByRole('alert')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /retry|try again/i }));

    expect(await screen.findByText('cat')).toBeInTheDocument();
    expect(sequence()).toEqual([
      `GET ${SESSION_PATH}`,
      `POST ${NEXT_CARD_PATH}`,
      `GET ${SESSION_PATH}`,
    ]);
  });

  it('reserves again only after GET /sessions/{id} confirms no card was assigned', async () => {
    const { user } = renderPractice({
      getSession: [practiceSession(null), practiceSession(null)],
      nextCard: [{ problem: unavailable }, nextCard(catCard, 4)],
    });

    expect(await screen.findByRole('alert')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /retry|try again/i }));

    expect(await screen.findByText('cat')).toBeInTheDocument();
    expect(sequence()).toEqual([
      `GET ${SESSION_PATH}`,
      `POST ${NEXT_CARD_PATH}`,
      `GET ${SESSION_PATH}`,
      `POST ${NEXT_CARD_PATH}`,
    ]);
  });

  it('keeps the rating step after a Problem Details failure and re-sends the same value', async () => {
    const { user } = renderPractice({
      getSession: [practiceSession(catCard)],
      answer: [assessment(CAT_CARD_ID, 'кошка', 'exact', CANONICAL.cat)],
      rating: [{ problem: unavailable }, rating(CAT_CARD_ID, 2)],
      nextCard: [nextCard(dogCard, 5)],
    });

    await answer(user, 'кошка');
    await user.click(ratingButton(await difficultyGroup(), 2));
    expect(await screen.findByRole('alert')).toBeInTheDocument();
    expect(requestsTo('POST', NEXT_CARD_PATH)).toHaveLength(0);

    await user.click(queryRetryButton() ?? ratingButton(await difficultyGroup(), 2));
    await continueAfterRating(user, () => screen.queryByText('dog') !== null);

    const puts = requestsTo('PUT', ratingPath(CAT_CARD_ID));
    expect(puts.map((p) => p.body)).toEqual([{ value: 2 }, { value: 2 }]);
  });

  it('shows the terminal next-card result returned by the API', async () => {
    renderPractice({
      getSession: [practiceSession(null)],
      nextCard: [terminal('daily_limit_reached')],
    });

    expect(await screen.findByText(TERMINAL_MESSAGE.daily_limit_reached)).toBeInTheDocument();
    expect(screen.queryByRole('textbox', { name: /answer|translation/i })).not.toBeInTheDocument();
  });

  it('shows a Problem Details error for a missing session', async () => {
    renderPractice({
      getSession: [{ problem: problem(404, 'NOT_FOUND', 'Session was not found.') }],
    });

    expect(await screen.findByRole('alert')).toBeInTheDocument();
    expect(requestsTo('POST', NEXT_CARD_PATH)).toHaveLength(0);
  });
});

describe('Decks HTTP adapter — card endpoints', () => {
  const api = () => createDecksApi({ baseUrl: TEST_API_BASE_URL, learnerContext });

  it('maps GET /sessions/{id}, POST next-card, POST answer and PUT rating responses', async () => {
    server.use(
      ...cardPracticeHandlers(requests, {
        getSession: [practiceSession(catCard)],
        nextCard: [nextCard(dogCard, 5)],
        answer: [assessment(DOG_CARD_ID, 'собака', 'exact', CANONICAL.dog)],
        rating: [rating(DOG_CARD_ID, 1)],
      }),
    );
    const client = api();

    await expect(client.getSession(PRACTICE_SESSION_ID)).resolves.toEqual(practiceSession(catCard));
    await expect(client.reserveNextCard(PRACTICE_SESSION_ID)).resolves.toEqual(
      nextCard(dogCard, 5),
    );
    await expect(client.submitAnswer(DOG_CARD_ID, { answer: 'собака' }, 'key-1')).resolves.toEqual(
      assessment(DOG_CARD_ID, 'собака', 'exact', CANONICAL.dog),
    );
    await expect(client.setCardRating(DOG_CARD_ID, { value: 1 })).resolves.toEqual(
      rating(DOG_CARD_ID, 1),
    );

    expect(sequence()).toEqual([
      `GET ${SESSION_PATH}`,
      `POST ${NEXT_CARD_PATH}`,
      `POST ${answerPath(DOG_CARD_ID)}`,
      `PUT ${ratingPath(DOG_CARD_ID)}`,
    ]);
    for (const request of requests) expectContextHeaders(request);
    expect(requests[2]?.headers['idempotency-key']).toBe('key-1');
    expect(requests[2]?.body).toEqual({ answer: 'собака' });
    expect(requests[3]?.body).toEqual({ value: 1 });
  });

  it('rejects with DecksApiError carrying the Problem Details status and code', async () => {
    const conflict = problem(409, 'CARD_ALREADY_ASSESSED', 'This card was already assessed.');
    server.use(...cardPracticeHandlers(requests, { answer: [{ problem: conflict }] }));

    const error = await api()
      .submitAnswer(CAT_CARD_ID, { answer: 'кошка' }, 'key-2')
      .catch((e: unknown) => e);

    expect(error).toBeInstanceOf(DecksApiError);
    expect(error).toMatchObject({ status: 409, code: 'CARD_ALREADY_ASSESSED', problem: conflict });
  });
});
