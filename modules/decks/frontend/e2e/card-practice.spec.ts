// Browser-level card-practice tests at `/sessions/{sessionId}` (D-036). The
// Vite app runs for real in Chromium; every Decks API call is answered by
// deterministic `page.route` handlers, so no backend or database is needed.
import { expect, test, type Page, type Request } from '@playwright/test';
import type {
  AnswerAssessment,
  NextCardResult,
  Rating,
  Session,
  SetRatingRequest,
  SubmitAnswerRequest,
} from '../src/api/types';
import {
  CANONICAL,
  CAT_CARD_ID,
  PRACTICE_SESSION_ID,
  assessment,
  catCard,
  dogCard,
  nextCard,
  practiceSession,
  rating,
  terminal,
} from '../src/test/practiceFixtures';

// Dev learner context the app uses when no VITE_DECKS_DEV_* override is set.
const DEV_CONTEXT_HEADERS = {
  'x-user-id': 'local-dev-user',
  'x-learning-language': 'en',
  'x-interface-locale': 'ru-RU',
  'x-cefr-level': 'A1',
};

// 2026-03-10T22:30Z is already 2026-03-11 in Tokyo.
const BROWSER_TIMEZONE = 'Asia/Tokyo';
const NOW = new Date('2026-03-10T22:30:00Z');
const LOCAL_DATE = '2026-03-11';

const API_PREFIX = '/api/v1/decks';
const SESSION_PATH = `/sessions/${PRACTICE_SESSION_ID}`;

test.use({ timezoneId: BROWSER_TIMEZONE });

interface CardScript {
  session: Session;
  nextCard: NextCardResult[];
  answer?: (cardId: string, body: SubmitAnswerRequest) => AnswerAssessment;
  rating?: (cardId: string, body: SetRatingRequest) => Rating;
}

interface DecksTraffic {
  requests: Request[];
  keys: string[];
  unexpected: string[];
}

async function routeDecksApi(page: Page, script: CardScript): Promise<DecksTraffic> {
  const traffic: DecksTraffic = { requests: [], keys: [], unexpected: [] };
  const nextCards = [...script.nextCard];
  await page.route(`**${API_PREFIX}/**`, async (route) => {
    const request = route.request();
    traffic.requests.push(request);
    const path = new URL(request.url()).pathname.slice(API_PREFIX.length);
    const key = `${request.method()} ${path}`;
    traffic.keys.push(key);
    const card = /^\/cards\/([^/]+)\/(answer|rating)$/.exec(path);
    if (key === `GET ${SESSION_PATH}`) return route.fulfill({ json: script.session });
    if (key === `POST ${SESSION_PATH}/next-card`) {
      const result = nextCards.length > 1 ? nextCards.shift() : nextCards[0];
      if (result) return route.fulfill({ json: result });
    }
    if (card && request.method() === 'POST' && card[2] === 'answer' && script.answer) {
      const body = request.postDataJSON() as SubmitAnswerRequest;
      return route.fulfill({ json: script.answer(card[1]!, body) });
    }
    if (card && request.method() === 'PUT' && card[2] === 'rating' && script.rating) {
      const body = request.postDataJSON() as SetRatingRequest;
      return route.fulfill({ json: script.rating(card[1]!, body) });
    }
    traffic.unexpected.push(key);
    return route.fulfill({
      status: 404,
      contentType: 'application/problem+json',
      body: JSON.stringify({
        type: 'about:blank',
        title: 'Not Found',
        status: 404,
        detail: `No E2E route for ${key}`,
        code: 'NOT_FOUND',
        request_id: 'e2e',
      }),
    });
  });
  return traffic;
}

/**
 * Request keys in order, with consecutive repeated `GET`s collapsed: the dev
 * server runs React StrictMode, which may repeat an idempotent read. Writes
 * (`POST`/`PUT`) are never collapsed, so a duplicated reservation, answer or
 * rating still fails the assertion.
 */
function sequenceOf(traffic: DecksTraffic) {
  return traffic.keys.filter((key, i) => !(key.startsWith('GET ') && key === traffic.keys[i - 1]));
}

function expectContextHeaders(request: Request) {
  expect(request.headers()).toMatchObject({
    ...DEV_CONTEXT_HEADERS,
    'x-device-timezone': BROWSER_TIMEZONE,
    'x-local-date': LOCAL_DATE,
  });
}

test.beforeEach(async ({ page }) => {
  await page.clock.setFixedTime(NOW);
});

test('practises a card: prompt → assessment → rating → next card', async ({ page }) => {
  const traffic = await routeDecksApi(page, {
    session: practiceSession(null),
    nextCard: [nextCard(catCard, 4), nextCard(dogCard, 5)],
    answer: (cardId, body) => assessment(cardId, body.answer, 'near', CANONICAL.cat),
    rating: (cardId, body) => rating(cardId, body.value),
  });
  await page.goto(SESSION_PATH);

  // Prompt
  await expect(page.getByText('cat', { exact: true })).toBeVisible();
  await expect(page.getByText(CANONICAL.cat)).toHaveCount(0);
  await expect(page.getByRole('button', { name: /skip/i })).toHaveCount(0);

  // Answer → backend assessment with text label and canonical answer
  const answerRequest = page.waitForRequest(
    (r) => r.method() === 'POST' && r.url().endsWith(`/cards/${CAT_CARD_ID}/answer`),
  );
  await page.getByRole('textbox', { name: /answer|translation/i }).fill(' Кошка!');
  await page.getByRole('button', { name: /submit|check/i }).click();
  const answerPost = await answerRequest;
  expect(answerPost.postDataJSON()).toEqual({ answer: ' Кошка!' });
  expect(answerPost.headers()['idempotency-key']).toMatch(/^.{1,200}$/);

  const result = page.getByRole('region', { name: /assessment/i });
  await expect(result).toContainText(/\bnear\b|almost|close/i);
  await expect(result).toContainText(CANONICAL.cat);

  // Rating is required before moving on
  const nextAction = page.getByRole('button', { name: /next card|continue/i });
  await expect(nextAction.and(page.locator(':enabled'))).toHaveCount(0);
  await expect(page.getByRole('button', { name: /skip/i })).toHaveCount(0);

  const ratingRequest = page.waitForRequest(
    (r) => r.method() === 'PUT' && r.url().endsWith(`/cards/${CAT_CARD_ID}/rating`),
  );
  await page
    .getByRole('group', { name: /difficulty/i })
    .getByRole('button', { name: /^3\b/ })
    .click();
  expect((await ratingRequest).postDataJSON()).toEqual({ value: 3 });

  // Next card: automatic, or through a "Next card" action after the saved rating
  const dog = page.getByText('dog', { exact: true });
  await expect(dog.or(nextAction)).toBeVisible();
  if (!(await dog.isVisible())) await nextAction.click();
  await expect(dog).toBeVisible();
  await expect(page.getByText(CANONICAL.cat)).toHaveCount(0);
  await expect(page.getByRole('textbox', { name: /answer|translation/i })).toHaveValue('');

  expect(sequenceOf(traffic)).toEqual([
    `GET ${SESSION_PATH}`,
    `POST ${SESSION_PATH}/next-card`,
    `POST /cards/${CAT_CARD_ID}/answer`,
    `PUT /cards/${CAT_CARD_ID}/rating`,
    `POST ${SESSION_PATH}/next-card`,
  ]);
  for (const request of traffic.requests) expectContextHeaders(request);
  expect(traffic.unexpected).toEqual([]);
});

test('shows the daily-limit result instead of a card', async ({ page }) => {
  const traffic = await routeDecksApi(page, {
    session: practiceSession(null),
    nextCard: [terminal('daily_limit_reached')],
  });
  await page.goto(SESSION_PATH);

  await expect(
    page.getByText(/daily (limit|allowance|quota)[^.]*(reached|exhausted|used up)/i),
  ).toBeVisible();
  await expect(page.getByRole('textbox', { name: /answer|translation/i })).toHaveCount(0);
  await expect(page.getByRole('group', { name: /difficulty/i })).toHaveCount(0);
  expect(sequenceOf(traffic)).toEqual([`GET ${SESSION_PATH}`, `POST ${SESSION_PATH}/next-card`]);
  expect(traffic.unexpected).toEqual([]);
});

test('resumes the current awaiting-answer card without reserving another', async ({ page }) => {
  const traffic = await routeDecksApi(page, {
    session: practiceSession(dogCard),
    nextCard: [nextCard(catCard, 4)],
  });
  await page.goto(SESSION_PATH);

  await expect(page.getByText('dog', { exact: true })).toBeVisible();
  await expect(page.getByRole('textbox', { name: /answer|translation/i })).toBeEditable();
  expect(sequenceOf(traffic)).toEqual([`GET ${SESSION_PATH}`]);
});
