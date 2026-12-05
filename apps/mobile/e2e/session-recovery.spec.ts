import { expect, test } from '@playwright/test';

// Exercise the real routing/cache/UI with controlled API failures. No database or external
// service is changed, and no refresh tokens from a real account enter the test.
for (const recoverable of [true, false]) {
  test(
    recoverable
      ? 'recovers an expired session without leaving home'
      : 'revoked session redirects to login with a clear notice',
    async ({ page }) => {
      let refreshes = 0;
      let overviews = 0;
      const user = {
        id: '00000000-0000-4000-8000-000000000001',
        email: 'session-test@example.com',
        fullName: 'Session Test',
        emailVerified: true,
      };
      await page.addInitScript(() =>
        localStorage.setItem('homevolve.refreshToken', 'test-refresh'),
      );
      await page.routeWebSocket('**/api/ws', (ws) => {
        ws.onMessage(() => ws.send(JSON.stringify({ type: 'ready' })));
      });
      await page.route('**/api/**', async (route) => {
        const path = new URL(route.request().url()).pathname;
        if (route.request().method() === 'OPTIONS') {
          await route.fulfill({
            status: 204,
            headers: {
              'Access-Control-Allow-Origin': '*',
              'Access-Control-Allow-Headers': '*',
              'Access-Control-Allow-Methods': '*',
            },
          });
          return;
        }
        if (path === '/api/auth/refresh') {
          refreshes++;
          await route.fulfill({
            status: refreshes === 1 || recoverable ? 200 : 401,
            json:
              refreshes === 1 || recoverable
                ? {
                    accessToken: `test-access-${refreshes}`,
                    refreshToken: `test-refresh-${refreshes}`,
                    user,
                  }
                : { code: 'UNAUTHENTICATED' },
          });
        } else if (path === '/api/my-buildings') {
          overviews++;
          await route.fulfill({
            status: overviews === 1 ? 401 : 200,
            json: overviews === 1 ? { code: 'UNAUTHENTICATED' } : { buildings: [], requests: [] },
          });
        } else if (path === '/api/my-buildings/updates') {
          await route.fulfill({ json: [] });
        } else if (path === '/api/push/config') {
          await route.fulfill({ json: { webPublicKey: null, android: false } });
        } else {
          await route.fulfill({ json: {} });
        }
      });
      await page.goto('/home');
      if (recoverable) {
        await expect(page.getByRole('heading', { name: 'Моите сгради' })).toBeVisible();
        await expect.poll(() => overviews).toBe(2);
        await expect(page.getByText('Нещо се обърка. Опитай отново.')).not.toBeVisible();
        await expect(page).toHaveURL(/\/home$/);
      } else {
        await expect(page).toHaveURL(/\/login$/);
        await expect(page.getByRole('heading', { name: 'Вход', exact: true })).toBeVisible();
        await expect(
          page.getByText('Сесията ти е изтекла или е прекратена. Влез отново в профила си.'),
        ).toBeVisible();
        await expect
          .poll(() => page.evaluate(() => localStorage.getItem('homevolve.refreshToken')))
          .toBeNull();
      }
      expect(refreshes).toBe(2);
    },
  );
}

test('a sign-in made while the app is still starting stays signed in', async ({ page }) => {
  // The login form can appear before the minimum splash time is over; the start-up check that
  // found no stored session must not sign out the person who has just signed in meanwhile.
  await page.goto('/login');
  await page.getByLabel('Имейл').fill('sobstvenik@example.com');
  await page.getByLabel('Парола', { exact: true }).fill('HomEvolve-Demo-2026');
  await page.getByRole('button', { name: 'Влез', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Моите сгради' })).toBeVisible();
  await page.waitForTimeout(1000);
  await expect(page).toHaveURL(/\/home$/);
  await expect(page.getByRole('heading', { name: 'Моите сгради' })).toBeVisible();
});
