// Browser-level progress-history tests at `/progress` (D-036). The Vite app
// runs for real in Chromium; `GET /progress` is answered by a deterministic
// `page.route` handler, so no backend or database is needed.
import { expect, test, type Page, type Request } from '@playwright/test';
import type { ProgressPeriod } from '../src/api/types';
import { progressByPeriod } from '../src/test/practiceFixtures';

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

interface ProgressTraffic {
  requests: Request[];
  unexpected: string[];
}

async function routeProgressApi(page: Page): Promise<ProgressTraffic> {
  const traffic: ProgressTraffic = { requests: [], unexpected: [] };
  await page.route(`**${API_PREFIX}/**`, async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname.slice(API_PREFIX.length);
    const period = url.searchParams.get('period') as ProgressPeriod | null;
    if (
      request.method() === 'GET' &&
      path === '/progress' &&
      period &&
      period in progressByPeriod
    ) {
      traffic.requests.push(request);
      return route.fulfill({ json: progressByPeriod[period] });
    }
    traffic.unexpected.push(`${request.method()} ${path}${url.search}`);
    return route.fulfill({
      status: 404,
      contentType: 'application/problem+json',
      body: JSON.stringify({
        type: 'about:blank',
        title: 'Not Found',
        status: 404,
        detail: 'No E2E route',
        code: 'NOT_FOUND',
        request_id: 'e2e',
      }),
    });
  });
  return traffic;
}

/**
 * Requested periods in order, with consecutive repeats collapsed: the dev
 * server runs React StrictMode, which may repeat an idempotent load.
 */
function periodsOf(traffic: ProgressTraffic) {
  const periods = traffic.requests.map((r) => new URL(r.url()).searchParams.get('period'));
  return periods.filter((period, i) => period !== periods[i - 1]);
}

test.beforeEach(async ({ page }) => {
  await page.clock.setFixedTime(NOW);
});

test('shows the day summary by default and switches to week and month', async ({ page }) => {
  const traffic = await routeProgressApi(page);
  await page.goto('/progress');

  const summary = page.getByRole('region', { name: /summary/i });
  const day = page.getByRole('radio', { name: /day/i });
  const week = page.getByRole('radio', { name: /week/i });
  const month = page.getByRole('radio', { name: /month/i });

  // Day (default): 12 attempts, 9 successful, 7/2/3 outcomes, 75%, 2.4
  await expect(day).toBeChecked();
  await expect(summary).toContainText(/attempts\D*12(?!\d)/i);
  await expect(summary).toContainText(/successful( attempts)?\D*9(?!\d)/i);
  await expect(summary).toContainText(/exact\D*7(?!\d)/i);
  await expect(summary).toContainText(/near\D*2(?!\d)/i);
  await expect(summary).toContainText(/incorrect\D*3(?!\d)/i);
  await expect(summary).toContainText(/success rate\D*75\s?%/i);
  await expect(summary).toContainText(/(mean|average) difficulty\D*2[.,]4(?!\d)/i);
  expect(periodsOf(traffic)).toEqual(['day']);

  // Week: 48 attempts, 62.5%, 3.1
  const weekRequest = page.waitForRequest((r) => r.url().includes('/progress?period=week'));
  await week.check();
  await weekRequest;
  await expect(week).toBeChecked();
  await expect(summary).toContainText(/attempts\D*48(?!\d)/i);
  await expect(summary).toContainText(/success rate\D*(62[.,]5|63)\s?%/i);
  await expect(summary).toContainText(/(mean|average) difficulty\D*3[.,]1(?!\d)/i);

  // Month: 160 attempts, 85%, 1.7
  const monthRequest = page.waitForRequest((r) => r.url().includes('/progress?period=month'));
  await month.check();
  await monthRequest;
  await expect(month).toBeChecked();
  await expect(day).not.toBeChecked();
  await expect(summary).toContainText(/attempts\D*160(?!\d)/i);
  await expect(summary).toContainText(/success rate\D*85\s?%/i);
  await expect(summary).toContainText(/(mean|average) difficulty\D*1[.,]7(?!\d)/i);

  expect(periodsOf(traffic)).toEqual(['day', 'week', 'month']);
  for (const request of traffic.requests) {
    expect(request.headers()).toMatchObject({
      ...DEV_CONTEXT_HEADERS,
      'x-device-timezone': BROWSER_TIMEZONE,
      'x-local-date': LOCAL_DATE,
    });
  }
  expect(traffic.unexpected).toEqual([]);
});
