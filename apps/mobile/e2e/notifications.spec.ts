import { APIRequestContext, expect, Page, test } from '@playwright/test';

/** "Известия" (Figma 740:1715). Uses the demo data of „Изгрев“. */

const API = 'http://localhost:3000/api';
const DEMO_PASSWORD = 'HomEvolve-Demo-2026';

async function token(request: APIRequestContext, email: string): Promise<string> {
  const response = await request.post(`${API}/auth/login`, {
    data: { email, password: DEMO_PASSWORD },
  });
  expect(response.ok()).toBeTruthy();
  return (await response.json()).accessToken;
}

async function signIn(page: Page, email: string): Promise<void> {
  await page.goto('/login');
  await page.getByLabel('Имейл').fill(email);
  await page.getByLabel('Парола', { exact: true }).fill(DEMO_PASSWORD);
  await page.getByRole('button', { name: 'Влез' }).click();
  await expect(page.getByRole('heading', { name: 'Моите сгради' })).toBeVisible();
}

test('an announcement reaches the bell and opens the building chat', async ({ page, request }) => {
  const owner = await token(request, 'sobstvenik@example.com');
  const headers = { Authorization: `Bearer ${owner}` };
  // Start from an empty bell, so this test does not depend on the others.
  await request.post(`${API}/notifications/read-all`, { headers });
  const buildings = (await (await request.get(`${API}/my-buildings`, { headers })).json())
    .buildings;
  const izgrev = buildings.find((b: { name: string }) => b.name === 'Блок „Изгрев“');
  const text = `Утре от 9 до 12 ч. спира водата (${test.info().project.name} ${Date.now()}).`;
  const manager = { Authorization: `Bearer ${await token(request, 'upravitel@example.com')}` };
  const sent = await request.post(`${API}/buildings/${izgrev.id}/announcements`, {
    headers: manager,
    data: { text },
  });
  expect(sent.status()).toBe(201);

  await signIn(page, 'sobstvenik@example.com');
  await page.getByRole('link', { name: /^Блок „Изгрев“/ }).click();
  await page.getByRole('button', { name: /Известия, \d+ непрочетени/ }).click();
  await expect(page.getByRole('heading', { name: 'Известия' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Днес' })).toBeVisible();
  const item = page
    .getByRole('button', { name: /Обявление от управлението/ })
    .filter({ hasText: text });
  await expect(item).toBeVisible();
  await expect(item.getByText('Непрочетено')).toBeAttached();
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: test.info().outputPath('notifications.png'), fullPage: true });

  await item.click();
  await expect(page).toHaveURL(new RegExp(`/buildings/${izgrev.id}/community`));
  await page.goBack();
  await expect(item.getByText('Непрочетено')).toHaveCount(0);
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
});

test('an empty bell points to the settings', async ({ page }) => {
  // Without a building there is nothing to be notified about.
  await signIn(page, 'bez.sgrada@example.com');
  await page.goto('/notifications');
  await expect(page.getByRole('heading', { name: 'Няма известия' })).toBeVisible();
  await page.getByRole('link', { name: 'Настройки на известията' }).click();
  await expect(page).toHaveURL(/\/profile\/notifications/);
});
