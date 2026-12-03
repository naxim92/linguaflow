import { defineConfig, devices } from '@playwright/test';

const port = Number(process.env.E2E_PORT ?? 4174);
const baseURL = `http://127.0.0.1:${port}`;

// E2E tests run against the Vite dev server. Every Decks API call is answered
// by deterministic `page.route` handlers, so no backend is needed.
export default defineConfig({
  testDir: './e2e',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: 0,
  reporter: process.env.CI ? 'line' : [['list'], ['html', { open: 'never' }]],
  use: {
    baseURL,
    trace: 'retain-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: {
    command: `npm run dev -- --host 127.0.0.1 --port ${port} --strictPort`,
    url: baseURL,
    reuseExistingServer: !process.env.CI,
    env: {
      VITE_DECKS_API_BASE_URL: '/api/v1/decks',
      // Unrouted API calls must not reach a developer's local backend.
      DECKS_API_PROXY_TARGET: 'http://127.0.0.1:9',
    },
  },
});
