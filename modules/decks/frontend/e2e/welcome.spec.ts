// Browser-level welcome-screen tests. The Vite app runs for real in Chromium;
// every Decks API call is answered by deterministic `page.route` handlers.
// These tests stop at the start/resume boundary: they never assert card
// practice or history UI.
import { expect, test, type Page, type Request } from '@playwright/test';
import type { CreateSessionRequest } from '../src/api/types';
import {
  availableFilters,
  createdSession,
  dailyBatch,
  normalizeFilters,
  todaysSessions,
} from '../src/test/fixtures';

// Dev learner context the app uses when no VITE_DECKS_DEV_* override is set;
// it matches the backend's DECKS_DEV_* defaults.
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

test.use({ timezoneId: BROWSER_TIMEZONE });

interface DecksTraffic {
  requests: Request[];
  unexpected: string[];
}

async function routeDecksApi(page: Page): Promise<DecksTraffic> {
  const traffic: DecksTraffic = { requests: [], unexpected: [] };
  await page.route(`**${API_PREFIX}/**`, async (route) => {
    const request = route.request();
    traffic.requests.push(request);
    const path = new URL(request.url()).pathname.slice(API_PREFIX.length);
    const key = `${request.method()} ${path}`;
    switch (key) {
      case 'GET /daily-batch':
        return route.fulfill({ json: dailyBatch });
      case 'GET /filters':
        return route.fulfill({ json: availableFilters });
      case 'GET /sessions': {
        const status = new URL(request.url()).searchParams.get('status');
        const items = status ? todaysSessions.filter((s) => s.status === status) : todaysSessions;
        return route.fulfill({ json: { items } });
      }
      case 'POST /sessions': {
        const body = request.postDataJSON() as CreateSessionRequest;
        return route.fulfill({ status: 201, json: createdSession(body.filters) });
      }
      default:
        // Requests past the welcome boundary are not part of these tests.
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
    }
  });
  return traffic;
}

function welcomeRequestsOf(traffic: DecksTraffic) {
  return traffic.requests.filter((request) => {
    const path = new URL(request.url()).pathname.slice(API_PREFIX.length);
    return ['/daily-batch', '/filters', '/sessions'].includes(path);
  });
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

test('loads the welcome screen with quota, filters and unfinished sessions', async ({ page }) => {
  const traffic = await routeDecksApi(page);
  await page.goto('/');

  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
  const quota = page.getByRole('region', { name: /daily (quota|allowance)/i });
  await expect(quota).toContainText(/\b5\b/);
  await expect(quota).toContainText(/\b15\b/);
  await expect(quota).toContainText(/\b20\b/);

  const tags = page.getByRole('group', { name: /tags/i });
  await expect(tags.getByRole('checkbox', { name: 'food' })).toBeVisible();
  await expect(tags.getByRole('checkbox', { name: 'travel' })).toBeVisible();
  const partsOfSpeech = page.getByRole('group', { name: /parts? of speech/i });
  await expect(partsOfSpeech.getByRole('checkbox', { name: 'noun' })).toBeVisible();
  await expect(partsOfSpeech.getByRole('checkbox', { name: 'verb' })).toBeVisible();

  const unfinished = page.getByRole('list', { name: /unfinished sessions/i });
  await expect(unfinished.getByRole('button', { name: /resume/i })).toHaveCount(2);

  const welcomeRequests = welcomeRequestsOf(traffic);
  expect(welcomeRequests.length).toBeGreaterThanOrEqual(3);
  for (const request of welcomeRequests) expectContextHeaders(request);
  expect(traffic.unexpected).toEqual([]);
});

test('starts a new session with the selected filters', async ({ page }) => {
  await routeDecksApi(page);
  await page.goto('/');

  await page
    .getByRole('group', { name: /tags/i })
    .getByRole('checkbox', { name: 'travel' })
    .check();
  await page
    .getByRole('group', { name: /parts? of speech/i })
    .getByRole('checkbox', { name: 'noun' })
    .check();

  const createRequest = page.waitForRequest(
    (request) =>
      request.method() === 'POST' && new URL(request.url()).pathname === `${API_PREFIX}/sessions`,
  );
  await page.getByRole('button', { name: /start (a )?new session/i }).click();
  const request = await createRequest;

  expectContextHeaders(request);
  const body = request.postDataJSON() as CreateSessionRequest;
  expect(normalizeFilters(body.filters)).toEqual({ tags: ['travel'], parts_of_speech: ['noun'] });
});

test('resumes an unfinished session without creating a new one', async ({ page }) => {
  const traffic = await routeDecksApi(page);
  await page.goto('/');

  await page
    .getByRole('list', { name: /unfinished sessions/i })
    .getByRole('listitem')
    .filter({ hasText: 'food' })
    .getByRole('button', { name: /resume/i })
    .click();

  expect(
    traffic.requests.filter((r) => r.method() === 'POST' && r.url().endsWith('/sessions')),
  ).toHaveLength(0);
});
