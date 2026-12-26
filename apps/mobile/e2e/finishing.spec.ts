import { expect, test } from '@playwright/test';
import {
  addNeighbour,
  API,
  expectNoHorizontalOverflow,
  newBuilding,
  openFromMenu,
  shot,
  signInWith,
} from './finance-helpers';
import { MailCatcher } from './mail-catcher';

/** No connection at start, the QR invitation, the first steps, help and the menu of a computer. */

const mail = new MailCatcher();

test.beforeAll(() => mail.start());
test.afterAll(() => mail.stop());

test('without a connection the app waits and goes in by itself', async ({ page, request }) => {
  const fresh = await newBuilding(request, mail, 'offline');
  await signInWith(page, fresh.refreshToken);
  let connected = false;
  await page.route('**/api/**', (route) => (connected ? route.continue() : route.abort()));

  await page.goto('/home');
  await expect(page.getByRole('heading', { name: 'Няма връзка' })).toBeVisible();
  await expect(page.getByLabel('Парола')).toHaveCount(0);
  await shot(page, 'offline');
  await page.getByRole('button', { name: 'Опитай пак' }).click();
  await expect(page.getByRole('heading', { name: 'Няма връзка' })).toBeVisible();

  connected = true;
  await expect(page.getByRole('heading', { name: 'Моите сгради' })).toBeVisible({
    timeout: 15_000,
  });

  // Losing the network later only shows a line; the screen stays.
  await page.context().setOffline(true);
  await expect(page.getByText('Няма връзка с интернет')).toBeVisible();
  await page.context().setOffline(false);
  await expect(page.getByText('Няма връзка с интернет')).toHaveCount(0);
});

test('a manager invites with a QR code and finishes the first steps', async ({ page, request }) => {
  const fresh = await newBuilding(request, mail, 'invite');
  await signInWith(page, fresh.refreshToken);
  const base = `/buildings/${fresh.buildingId}`;
  await page.goto(base);
  await page.getByRole('tab', { name: 'Управление' }).click();
  await expect(page.getByText('0 от 3 готови')).toBeVisible();
  await page.getByRole('link', { name: /Покани съседите/ }).click();

  await expect(page.getByRole('heading', { name: 'Покани съседите' })).toBeVisible();
  await expect(page.getByText(fresh.joinCode)).toBeVisible();
  const qr = page.getByRole('img', { name: 'QR код за присъединяване към сградата' });
  await expect
    .poll(() => qr.evaluate((image: HTMLImageElement) => image.naturalWidth))
    .toBeGreaterThan(0);
  await expectNoHorizontalOverflow(page);
  await shot(page, 'invite');
  const [poster] = await Promise.all([
    page.waitForResponse(/invite-poster\.pdf/),
    page.getByRole('button', { name: 'Отвори за печат' }).click(),
  ]);
  expect(poster.status()).toBe(200);

  await page.goto(base);
  await page.getByRole('tab', { name: 'Управление' }).click();
  await expect(page.getByText('1 от 3 готови')).toBeVisible();
  await page.getByRole('button', { name: 'Скрий първите стъпки' }).click();
  await expect(page.getByRole('heading', { name: 'Първи стъпки' })).toHaveCount(0);
  // The personal view opens first and still has its own card. The hidden one stays hidden after it,
  // also once the finances it waits for have come.
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Първи стъпки' })).toBeVisible();
  const finances = page.waitForResponse(/\/finance\/manage/);
  await page.getByRole('tab', { name: 'Управление' }).click();
  await (await finances).finished();
  await expect(page.getByRole('heading', { name: 'Изискват действие' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Първи стъпки' })).toHaveCount(0);
});

test('a resident reaches a person from „Помощ“', async ({ page, request }) => {
  const fresh = await newBuilding(request, mail, 'help');
  const neighbour = await addNeighbour(request, mail, fresh, 'Иван Съседов', '3');
  await signInWith(page, neighbour.refreshToken);
  await page.goto(`/buildings/${fresh.buildingId}`);
  await openFromMenu(page, 'Помощ');
  await expect(page.getByRole('link', { name: /Проблем с приложението/ })).toHaveAttribute(
    'href',
    /^mailto:/,
  );
  await page.getByRole('link', { name: /Пиши на домоуправителя/ }).click();
  await expect(page).toHaveURL(/\/chat\//);
  await expect(page.getByText('Мария Касиерова').first()).toBeVisible();
});

test('a scanned invitation is still there after registering', async ({
  page,
  request,
  context,
}) => {
  const fresh = await newBuilding(request, mail, 'scan');
  await page.goto(`/join?code=${fresh.joinCode}`);
  await expect(page).toHaveURL(/\/login$/);

  // The confirmation email opens in another tab.
  const email = `scan-new-${test.info().project.name}-${Date.now()}@example.com`;
  await request.post(`${API}/auth/register`, {
    data: {
      fullName: 'Нов Съсед',
      email,
      password: 'finance-test-password',
      acceptedTerms: true,
    },
  });
  const message = await mail.waitFor(email, 'Потвърди');
  const token = message.text.match(/token=([\w%-]+)/)?.[1] ?? '';
  const tab = await context.newPage();
  await tab.goto(`/verify-email?token=${token}`);
  // With the code already known, the join screen goes straight to choosing the apartment.
  await expect(tab.getByText('Сградата е намерена')).toBeVisible();
  await expect(tab.getByText('Блок „Финанси“')).toBeVisible();
});

test('the annual report opens and the left menu shows only on a computer', async ({
  page,
  request,
}) => {
  const fresh = await newBuilding(request, mail, 'annual');
  await signInWith(page, fresh.refreshToken);
  const base = `/buildings/${fresh.buildingId}`;
  await page.goto(`${base}/finance/reports?condominium=${fresh.condominiumId}`);
  const button = page.getByRole('button', { name: /Годишен отчет \d{4}/ });
  await expect(button).toBeVisible();
  const [report] = await Promise.all([page.waitForResponse(/annual\.pdf/), button.click()]);
  expect(report.status()).toBe(200);

  await page.goto(base);
  const menu = page.getByRole('navigation', { name: 'Меню' });
  const computer = test.info().project.name === 'desktop';
  await expect(menu).toHaveCount(computer ? 1 : 0);
  await expectNoHorizontalOverflow(page);
  if (computer) {
    await expect(page.getByRole('button', { name: 'Отвори менюто „Още“' })).toBeHidden();
    await menu.getByRole('link', { name: 'Финанси' }).click();
    await expect(page).toHaveURL(/\/finance$/);
    await expect(menu.getByRole('link', { name: 'Финанси' })).toHaveAttribute(
      'aria-current',
      'page',
    );
  }
});
