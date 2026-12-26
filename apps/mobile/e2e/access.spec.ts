import { expect, Page, test } from '@playwright/test';

/**
 * Unlocking an entrance: the lock button on Home and "Моят вход" (Figma 540:693). Uses the demo data.
 * The demo controller on „Липите“ Вход А is not connected in tests, so a press must fail at once
 * and say so (nothing is queued, AT12); the controller side is covered by the API tests.
 */

const DEMO_PASSWORD = 'HomEvolve-Demo-2026';

async function holdUnlock(page: Page): Promise<void> {
  const button = page.getByRole('button', { name: 'Отключи', exact: true });
  await button.scrollIntoViewIfNeeded();
  const box = await button.boundingBox();
  if (!box) throw new Error('Unlock button is not visible');
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.down();
  await page.waitForTimeout(1150);
  await page.mouse.up();
}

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

async function openLipite(page: Page, email: string): Promise<void> {
  await page.goto('/login');
  await page.getByLabel('Имейл').fill(email);
  await page.getByLabel('Парола', { exact: true }).fill(DEMO_PASSWORD);
  await page.getByRole('button', { name: 'Влез' }).click();
  await page.getByRole('link', { name: /^Сграда „Липите“/ }).click();
}

test('an owner opens "Моят вход" and an offline controller is reported at once', async ({
  page,
}) => {
  await openLipite(page, 'sobstvenik@example.com');

  // The lock hides while "Още" is open (Figma 723:7181).
  const lock = page.getByRole('link', { name: 'Отключи входа' });
  await expect(lock).toBeVisible();
  await shot(page, 'home-lock');
  if (test.info().project.name !== 'desktop') {
    await page.getByRole('button', { name: 'Отвори менюто „Още“' }).click();
    await expect(lock).toBeHidden();
    // Tap the dimmed top of the screen: on a small phone the menu covers the middle.
    await page
      .getByRole('button', { name: 'Затвори менюто' })
      .first()
      .click({ position: { x: 8, y: 8 } });
  }

  await lock.click();
  await expect(page.getByRole('heading', { name: 'Моят вход' })).toBeVisible();
  await expect(page.getByText('Вход А · Главен вход')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Собственик' })).toBeVisible();
  await expect(page.getByText('Апартамент 12')).toBeVisible();
  await expect(page.getByText('Устройството няма връзка')).toBeVisible();
  await expect(page.getByText('Входът е заключен')).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await shot(page, 'unlock-idle');

  // Offline is known before a command: the control is disabled and no unlock is sent.
  await expect(page.getByRole('button', { name: 'Отключи', exact: true })).toBeDisabled();
  await expect(
    page.getByText('Устройството на входа няма връзка. Опитай след малко.'),
  ).toBeVisible();
  await shot(page, 'unlock-offline');

  await page.getByRole('button', { name: 'Как работи' }).click();
  await expect(page.getByRole('dialog', { name: 'Отключване на входа' })).toContainText(
    'демонстрация с макет',
  );
  await page.getByRole('button', { name: 'Разбрах' }).click();

  // The logo leads back to the building.
  await page.getByRole('link', { name: 'Назад' }).click();
  await expect(lock).toBeVisible();
});

test('someone with two entrances chooses which one to open', async ({ page }) => {
  // Owner of ап. 7 in А and manager of Б; only А has a controller.
  await openLipite(page, 'upravitel@example.com');
  await page.getByRole('link', { name: 'Отключи входа' }).click();

  const choice = page.getByRole('group', { name: 'Избери вход' });
  await expect(choice.getByRole('button', { name: 'Вход А' })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  await choice.getByRole('button', { name: 'Вход Б' }).click();
  await expect(page.getByRole('heading', { name: 'Домоуправител' })).toBeVisible();
  await expect(page.getByText('Няма устройство на входа')).toBeVisible();
  await expect(page.getByText('На този вход още няма монтирано устройство.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Отключи', exact: true })).toBeDisabled();
  await expectNoHorizontalOverflow(page);
  await shot(page, 'unlock-choose-entrance');
});

test('a tenant can open "Моят вход" before a controller is fitted', async ({ page }) => {
  // „Изгрев“ has no controller record yet: the right is there, the button is not.
  await page.goto('/login');
  await page.getByLabel('Имейл').fill('naematel@example.com');
  await page.getByLabel('Парола', { exact: true }).fill(DEMO_PASSWORD);
  await page.getByRole('button', { name: 'Влез' }).click();
  await page.getByRole('link', { name: /^Блок „Изгрев“/ }).click();
  await page.getByRole('link', { name: 'Отключи входа' }).click();
  await expect(page.getByRole('heading', { name: 'Наемател' })).toBeVisible();
  await expect(page.getByText('Няма устройство на входа')).toBeVisible();
});

test('unlock requires a hold and cancelling the hold sends no command', async ({ page }) => {
  // Give the UI an online synthetic controller; all unlock requests below are intercepted.
  await page.route('**/api/buildings/*/access', (route) =>
    route.fulfill({
      json: {
        buildingName: 'Сграда „Липите“',
        entrances: [
          {
            entranceId: '00000000-0000-4000-8000-000000000025',
            entrance: 'А',
            deviceName: 'Тестов контролер',
            online: true,
            relation: 'OWNER',
            unit: '12',
          },
        ],
      },
    }),
  );
  await openLipite(page, 'sobstvenik@example.com');
  await page.getByRole('link', { name: 'Отключи входа' }).click();
  const button = page.getByRole('button', { name: 'Отключи', exact: true });
  let requests = 0;
  await page.route('**/api/entrances/*/unlock', async (route) => {
    requests += 1;
    await route.fulfill({
      status: 201,
      json: {
        id: '00000000-0000-4000-8000-000000000001',
        status: 'FAILED',
        reason: 'DEVICE_OFFLINE',
      },
    });
  });
  await button.click();
  await page.waitForTimeout(1100);
  expect(requests).toBe(0);
  await button.focus();
  await page.keyboard.down('Space');
  await page.waitForTimeout(250);
  await page.keyboard.up('Space');
  await page.waitForTimeout(1100);
  expect(requests).toBe(0);
  await holdUnlock(page);
  expect(requests).toBe(1);
  await expect(page.getByText('Не успяхме да отключим')).toBeVisible();
});
