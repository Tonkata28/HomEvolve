import { expect, Page, test } from '@playwright/test';

/** All commands are intercepted: these tests never talk to a physical controller. */
async function openController(page: Page) {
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
  await page.goto('/login');
  await page.getByLabel('Имейл').fill('sobstvenik@example.com');
  await page.getByLabel('Парола', { exact: true }).fill('HomEvolve-Demo-2026');
  await page.getByRole('button', { name: 'Влез', exact: true }).click();
  await page.getByRole('link', { name: /^Сграда „Липите“/ }).click();
  await page.getByRole('link', { name: 'Отключи входа' }).click();
}

async function hold(page: Page) {
  const button = page.getByRole('button', { name: 'Отключи', exact: true });
  await expect(button).toBeEnabled();
  await button.scrollIntoViewIfNeeded();
  const box = await button.boundingBox();
  if (!box) throw new Error('Missing unlock button');
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.down();
  await page.waitForTimeout(1150);
  await page.mouse.up();
}

const id = '00000000-0000-4000-8000-000000000024';

test('lost status connection is explicit and recovery never repeats unlock', async ({ page }) => {
  let commands = 0;
  let disconnected = true;
  await page.route('**/api/entrances/*/unlock', async (route) => {
    commands++;
    await route.fulfill({ status: 201, json: { id, status: 'SENT', reason: null } });
  });
  await page.route('**/api/access/requests/*', async (route) => {
    if (disconnected) await route.abort('connectionfailed');
    else await route.fulfill({ json: { id, status: 'EXECUTED', reason: null } });
  });
  await openController(page);
  await hold(page);
  await expect(page.getByText('Загубена връзка', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Няма потвърждение', exact: true })).toBeDisabled();
  await page.screenshot({ path: test.info().outputPath('unknown-outcome.png'), fullPage: true });
  disconnected = false;
  await page.getByRole('button', { name: 'Провери статуса', exact: true }).click();
  await expect(page.getByText('Командата е изпълнена', { exact: true })).toBeVisible();
  expect(commands).toBe(1);
});

test('a stale SENT status stops the indefinite progress screen', async ({ page }) => {
  let commands = 0;
  await page.route('**/api/entrances/*/unlock', async (route) => {
    commands++;
    await route.fulfill({ status: 201, json: { id, status: 'SENT', reason: null } });
  });
  await page.route('**/api/access/requests/*', (route) =>
    route.fulfill({ json: { id, status: 'SENT', reason: null } }),
  );
  await openController(page);
  await page.clock.install();
  await hold(page);
  await expect(page.getByText('Изпращаме командата…', { exact: true })).toBeVisible();
  await page.clock.fastForward(36_000);
  await expect(
    page.getByText('Резултатът от командата е неизвестен', { exact: true }),
  ).toBeVisible();
  expect(commands).toBe(1);
});
