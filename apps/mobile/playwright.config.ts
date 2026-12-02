import { defineConfig } from '@playwright/test';

/**
 * End-to-end tests run the real app against the real API and database.
 * Each test runs at two phone widths and one desktop width, as the project rules require.
 *
 * Before running: start PostgreSQL (`pnpm db:up`, or `pnpm db:local`) and apply migrations (`pnpm db:migrate`).
 */
export default defineConfig({
  testDir: './e2e',
  testMatch: 'meeting-room.spec.ts',
  grep: /building chat/,
  repeatEach: 25,
  outputDir: './test-results',
  fullyParallel: false,
  workers: 1,
  reporter: [['list'], ['html', { open: 'never', outputFolder: 'playwright-report' }]],
  use: {
    baseURL: 'http://localhost:5173',
    locale: 'bg-BG',
    timezoneId: 'Europe/Sofia',
    trace: 'retain-on-failure',
  },
  projects: [
    {
      name: 'phone-412',
      use: {
        viewport: { width: 412, height: 917 },
        deviceScaleFactor: 2,
        hasTouch: true,
        isMobile: true,
      },
    },
    {
      name: 'phone-360',
      use: {
        viewport: { width: 360, height: 740 },
        deviceScaleFactor: 2,
        hasTouch: true,
        isMobile: true,
      },
    },
    { name: 'desktop', use: { viewport: { width: 1280, height: 800 } } },
  ],
  webServer: [
    {
      // The Python API (apps/api); it reads its settings from apps/api/.env.
      command: 'uv run uvicorn app.main:app --port 3000',
      cwd: '../api',
      url: 'http://localhost:3000/api/health',
      reuseExistingServer: true,
      timeout: 120_000,
      // The tests catch outgoing e-mail on this port (see e2e/mail-catcher.ts).
      // The suite signs in far more often than a person would, so the limiter is off here (never in production).
      env: { SMTP_HOST: 'localhost', SMTP_PORT: '2525', RATE_LIMIT_DISABLED: 'true' },
    },
    {
      command: 'pnpm exec vite',
      url: 'http://localhost:5173',
      reuseExistingServer: true,
      timeout: 60_000,
      // Social buttons are switched on here only to compare the layout with the design.
      env: { VITE_ENABLE_GOOGLE_LOGIN: 'true', VITE_ENABLE_FACEBOOK_LOGIN: 'true' },
    },
  ],
});
