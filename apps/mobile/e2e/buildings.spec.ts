import { APIRequestContext, expect, Page, test } from '@playwright/test';
import { MailCatcher } from './mail-catcher';

/**
 * "Моите сгради" and joining a building with a code (Figma row 2).
 * Uses the demo data from `uv run python -m app.seed` (codes LIPITEA7 / LIPITEB7, demo accounts).
 */

const API = 'http://localhost:3000/api';
const PASSWORD = 'correct-horse-battery';
const DEMO_PASSWORD = 'HomEvolve-Demo-2026';
const mail = new MailCatcher();

test.beforeAll(() => mail.start());
test.afterAll(() => mail.stop());

async function shot(page: Page, name: string): Promise<void> {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: test.info().outputPath(`${name}.png`), fullPage: true });
}

async function expectNoHorizontalOverflow(page: Page): Promise<void> {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
}

/** A fresh, confirmed account, made through the real API and the real confirmation e-mail. */
async function newConfirmedAccount(request: APIRequestContext): Promise<string> {
  const email = `join-${test.info().project.name}-${Date.now()}@example.com`;
  const registered = await request.post(`${API}/auth/register`, {
    data: { fullName: 'Нина Колева', email, password: PASSWORD, acceptedTerms: true },
  });
  expect(registered.status()).toBe(201);
  const message = await mail.waitFor(email, 'Потвърди');
  const token = decodeURIComponent(message.text.match(/token=([\w%-]+)/)?.[1] ?? '');
  expect((await request.post(`${API}/auth/verify-email`, { data: { token } })).status()).toBe(200);
  return email;
}

async function signIn(page: Page, email: string, password: string): Promise<void> {
  await page.goto('/login');
  await page.getByLabel('Имейл').fill(email);
  await page.getByLabel('Парола', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Влез' }).click();
  await expect(page.getByRole('heading', { name: 'Моите сгради' })).toBeVisible();
}

test('a newcomer finds the building by code and asks to join', async ({ page, request }) => {
  const email = await newConfirmedAccount(request);
  await signIn(page, email, PASSWORD);

  // Empty state.
  await expect(page.getByRole('heading', { name: 'Все още нямаш сграда' })).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await shot(page, 'my-buildings-empty');

  // Empty code, then a wrong code.
  await page.getByRole('button', { name: 'Присъедини се към сграда' }).click();
  await expect(page.getByRole('heading', { name: 'Присъединяване към сграда' })).toBeVisible();
  await page.getByRole('button', { name: 'Намери сградата' }).click();
  await expect(page.getByText('Въведи кода', { exact: true })).toBeVisible();
  await page.getByLabel('Уникален код на сградата').fill('NOPE1234');
  await page.getByRole('button', { name: 'Намери сградата' }).click();
  await expect(page.getByText('Не открихме сграда с този код')).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await shot(page, 'join-wrong-code');

  // The right code, typed carelessly.
  await page.getByLabel('Уникален код на сградата').fill('lipitea7 ');
  await page.getByRole('button', { name: 'Намери сградата' }).click();
  await expect(page.getByRole('heading', { name: 'Твоята сграда' })).toBeVisible();
  await expect(page.getByText('Сграда „Липите“')).toBeVisible();
  await expect(page.getByText('Сградата е намерена')).toBeVisible();

  // Tenant view: one apartment, the owner confirms.
  await page.getByText('Наемател', { exact: true }).click();
  await expect(page.getByText('Собственикът потвърждава достъпа')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Заяви допълнителен обект' })).toHaveCount(0);
  await shot(page, 'join-tenant');

  // Owner of two apartments. Sending without choosing is stopped on the spot.
  await page.getByText('Собственик', { exact: true }).click();
  await page.getByRole('button', { name: 'Изпрати заявка' }).click();
  await expect(page.getByRole('combobox', { name: 'Избери обект' }).first()).toHaveAttribute(
    'aria-invalid',
    'true',
  );
  await page
    .getByRole('combobox', { name: 'Избери обект' })
    .first()
    .selectOption({ label: 'Ап. 2 — етаж 1' });
  await page.getByRole('button', { name: 'Заяви допълнителен обект' }).click();
  await page
    .getByRole('combobox', { name: 'Избери обект' })
    .nth(1)
    .selectOption({ label: 'Ап. 3 — етаж 1' });
  await expectNoHorizontalOverflow(page);
  await shot(page, 'join-owner');
  await page.getByRole('button', { name: 'Изпрати заявка' }).click();

  // Back on "Моите сгради": two requests waiting.
  await expect(page.getByRole('heading', { name: 'Заявки' })).toBeVisible();
  await expect(page.getByText('Очаква одобрение')).toHaveCount(2);
  await shot(page, 'my-buildings-requests');

  // Cancelling both brings back the empty state.
  await page.getByRole('button', { name: 'Откажи заявката' }).first().click();
  await expect(page.getByText('Очаква одобрение')).toHaveCount(1);
  await page.getByRole('button', { name: 'Откажи заявката' }).click();
  await expect(page.getByRole('heading', { name: 'Все още нямаш сграда' })).toBeVisible();
});

test('a manager sees both buildings with roles; a tenant sees home and the waiting request', async ({
  page,
}) => {
  await signIn(page, 'upravitel@example.com', DEMO_PASSWORD);
  await expect(page.getByRole('link', { name: /^Сграда „Липите“/ })).toBeVisible();
  await expect(page.getByRole('link', { name: /^Блок „Изгрев“/ })).toBeVisible();
  await expect(page.getByText('Управител на Вход Б')).toBeVisible();
  await expect(page.getByText('Ап. 7 във Вход А')).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await shot(page, 'my-buildings-manager');

  await page.getByRole('button', { name: 'Профил' }).click();
  await page.getByRole('button', { name: 'Изход' }).click();
  await expect(page.getByRole('heading', { name: 'Вход' })).toBeVisible();

  await signIn(page, 'naematel@example.com', DEMO_PASSWORD);
  await expect(page.getByRole('link', { name: /^Блок „Изгрев“/ })).toBeVisible();
  await expect(page.getByText('Очаква одобрение')).toBeVisible();
  await shot(page, 'my-buildings-tenant');
});

test('a shared join link opens the building straight away, even after signing in first', async ({
  page,
}) => {
  // The link a manager shares (see joinLink in src/config.ts), opened while signed out.
  await page.goto('/join?code=LIPITEB7');
  await expect(page.getByRole('heading', { name: 'Вход' })).toBeVisible();
  await page.getByLabel('Имейл').fill('bez.sgrada@example.com');
  await page.getByLabel('Парола', { exact: true }).fill(DEMO_PASSWORD);
  await page.getByRole('button', { name: 'Влез' }).click();

  // No typing: the code from the link is looked up at once.
  await expect(page.getByRole('heading', { name: 'Твоята сграда' })).toBeVisible();
  await expect(page.getByText('Сграда „Липите“')).toBeVisible();
  await expect(page.getByText('Сградата е намерена')).toBeVisible();
  await shot(page, 'join-from-link');
});
