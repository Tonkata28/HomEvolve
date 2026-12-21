import { APIRequestContext, expect, Page, test } from '@playwright/test';
import { MailCatcher } from './mail-catcher';

/** Building home, "Още", management and approving a join request (Figma row 4). Uses the demo data. */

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

async function signIn(page: Page, email: string, password: string): Promise<void> {
  await page.goto('/login');
  await page.getByLabel('Имейл').fill(email);
  await page.getByLabel('Парола', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Влез' }).click();
  await expect(page.getByRole('heading', { name: 'Моите сгради' })).toBeVisible();
}

/** A fresh account that has asked to own apartment 9 in entrance Б of „Липите“. */
async function newcomerAsking(
  request: APIRequestContext,
): Promise<{ email: string; name: string }> {
  const email = `home-${test.info().project.name}-${Date.now()}@example.com`;
  // Unique per run: a run that failed half-way leaves its request behind, and names must not clash.
  const name = `Нов Съсед ${test.info().project.name} ${Date.now() % 100000}`;
  await request.post(`${API}/auth/register`, {
    data: { fullName: name, email, password: PASSWORD, acceptedTerms: true },
  });
  const message = await mail.waitFor(email, 'Потвърди');
  const token = decodeURIComponent(message.text.match(/token=([\w%-]+)/)?.[1] ?? '');
  const session = await (
    await request.post(`${API}/auth/verify-email`, { data: { token } })
  ).json();
  const headers = { Authorization: `Bearer ${session.accessToken}` };
  const found = await (
    await request.post(`${API}/join/lookup`, { headers, data: { code: 'LIPITEB7' } })
  ).json();
  const unit = found.entrances[0].units.find((u: { number: string }) => u.number === '9');
  const asked = await request.post(`${API}/join-requests`, {
    headers,
    data: { code: 'LIPITEB7', role: 'OWNER', unitIds: [unit.id] },
  });
  expect(asked.status()).toBe(201);
  return { email, name };
}

test('a manager approves a newcomer from the building home', async ({ page, request }) => {
  const newcomer = await newcomerAsking(request);

  await signIn(page, 'upravitel@example.com', DEMO_PASSWORD);
  await page.getByRole('link', { name: /^Сграда „Липите“/ }).click();

  // Owner-manager: personal view first, management one tab away.
  await expect(page.getByRole('tab', { name: 'Личен изглед' })).toHaveAttribute(
    'aria-selected',
    'true',
  );
  // The personal dashboard keeps the design's layout even with nothing to show (Figma 714:2995).
  await expect(page.getByRole('region', { name: /За плащане ·/ })).toBeVisible();
  await expect(
    page.getByRole('heading', { name: 'Да поставим ли велостойка пред вход Б?' }),
  ).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Предстоящи' })).toBeVisible();
  // The current seed includes fees for entrance A and an open poll for entrance B.
  await expect(page.getByRole('region', { name: /Таксата ти ·/ })).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await shot(page, 'home-personal');

  await page.getByRole('tab', { name: 'Управление' }).click();
  await expect(page.getByRole('heading', { name: 'Изискват действие' })).toBeVisible();
  await shot(page, 'home-management');

  // "Още" opens the speed dial; "Управление" leads to the management list.
  await page.getByRole('button', { name: 'Отвори менюто „Още“' }).click();
  // For a manager "Управление" takes the place of "Помощ" (Figma 723:7361).
  await expect(page.getByRole('button', { name: 'Помощ' })).toHaveCount(0);
  await shot(page, 'home-more-open');
  await page.getByRole('button', { name: 'Управление', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Управление на сградата' })).toBeVisible();
  await expect(page.getByText('Вход Б · LIPITEB7')).toBeVisible();
  await shot(page, 'manage');

  await page.getByRole('link', { name: /Входове и управители/ }).click();
  await expect(page.getByText('Ти · домоуправител · 12 обекта')).toBeVisible();
  await shot(page, 'manage-entrances');
  await page.getByRole('button', { name: 'Назад' }).click();

  await page.getByRole('link', { name: /Заявки за присъединяване/ }).click();
  const card = page.getByRole('listitem').filter({ hasText: newcomer.name });
  await expect(card.getByText('Ап. 9 във Вход Б · собственик')).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await shot(page, 'manage-requests');
  await card.getByRole('button', { name: 'Одобри' }).click();
  await expect(page.getByText(`${newcomer.name} е одобрен(а).`)).toBeVisible();
  await expect(page.getByRole('listitem').filter({ hasText: newcomer.name })).toHaveCount(0);

  // The newcomer now has the building, as an owner of apartment 9.
  await page.goto('/home');
  await page.getByRole('button', { name: 'Профил' }).click();
  await page.getByRole('button', { name: 'Изход' }).click();
  await signIn(page, newcomer.email, PASSWORD);
  await page.getByRole('link', { name: /^Сграда „Липите“/ }).click();
  await expect(page.getByRole('region', { name: /За плащане ·/ })).toBeVisible();
  // Not a manager: no tabs and no "Управление" in "Още".
  await expect(page.getByRole('tab')).toHaveCount(0);
  await page.getByRole('button', { name: 'Отвори менюто „Още“' }).click();
  await expect(page.getByRole('button', { name: 'Управление', exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: 'Помощ' }).click();
  await expect(page.getByRole('heading', { name: 'Помощ' })).toBeVisible();
  await page.getByRole('button', { name: 'Защо заявката ми чака одобрение?' }).click();
  await expect(page.getByText('Кодът само намира сградата.')).toBeVisible();
  await shot(page, 'help');

  // Apartment 9 is in "Сграда → Моите обекти" (it is not a card on Home, as in the design).
  await page.getByRole('button', { name: 'Назад' }).click();
  await page.getByRole('navigation').getByRole('link', { name: 'Сграда' }).click();
  await expect(page.getByRole('link', { name: /Апартамент 9/ })).toBeVisible();
});

test('the personal home shows what is due, the open poll, meetings and the monthly fee', async ({
  page,
}) => {
  await signIn(page, 'sobstvenik@example.com', DEMO_PASSWORD);
  await page.getByRole('link', { name: /^Блок „Изгрев“/ }).click();

  const due = page.getByRole('region', { name: /За плащане ·/ });
  await expect(due).toBeVisible();
  await expect(due.getByRole('link', { name: 'Детайли' })).toHaveAttribute('href', /\/finance$/);
  await expect(page.getByText('Кога да е пролетното почистване на мазето?')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Предстоящи' })).toBeVisible();
  await expect(page.getByText('Общо събрание').first()).toBeVisible();
  // Instead of signals, this month's fee split by item (Figma 751:2844).
  const fee = page.getByRole('region', { name: /Таксата ти ·/ });
  await expect(fee).toBeVisible();
  await expect(fee.getByText(/Почистване · \d/)).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await shot(page, 'home-personal-dashboard');

  await page.getByRole('link', { name: 'Събрания' }).click();
  await expect(page).toHaveURL(/community\?tab=meetings/);
});

test('the management home shows what was collected and the signals to process', async ({
  page,
}) => {
  await signIn(page, 'upravitel@example.com', DEMO_PASSWORD);
  await page.getByRole('link', { name: /^Блок „Изгрев“/ }).click();
  await expect(page.getByText(/Събрано за /)).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Предстоящи' })).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await shot(page, 'home-management-dashboard');
});

test('"Още" has the items of the design, in its order, and Услуги', async ({ page }) => {
  // Top to bottom (Figma 723:7181 resident, 723:7361 manager); Услуги was added below Документи.
  const menu = page.locator('ul').filter({ has: page.getByRole('button', { name: 'Документи' }) });

  await signIn(page, 'sobstvenik@example.com', DEMO_PASSWORD);
  await page.getByRole('link', { name: /^Блок „Изгрев“/ }).click();
  await page.getByRole('button', { name: 'Отвори менюто „Още“' }).click();
  await expect(menu.getByRole('button')).toHaveText([
    'Помощ',
    'Профил',
    'Контакти',
    'Документи',
    'Услуги',
  ]);
  await shot(page, 'more-resident');
  await menu.getByRole('button', { name: 'Контакти' }).click();
  await expect(page).toHaveURL(/\/community\/contacts$/);

  await page.goto('/home');
  await page.getByRole('button', { name: 'Профил' }).click();
  await page.getByRole('button', { name: 'Изход' }).click();
  await signIn(page, 'upravitel@example.com', DEMO_PASSWORD);
  await page.getByRole('link', { name: /^Блок „Изгрев“/ }).click();
  await page.getByRole('button', { name: 'Отвори менюто „Още“' }).click();
  await expect(menu.getByRole('button')).toHaveText([
    'Управление',
    'Профил',
    'Контакти',
    'Документи',
    'Услуги',
  ]);
  await shot(page, 'more-manager');
  await menu.getByRole('button', { name: 'Профил' }).click();
  await expect(page).toHaveURL(/\/profile$/);
});
