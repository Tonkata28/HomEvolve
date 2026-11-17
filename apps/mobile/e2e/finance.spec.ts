import { APIRequestContext, expect, Page, test } from '@playwright/test';
import { MailCatcher } from './mail-catcher';

/**
 * Finance (Figma row 6): a manager sets the fees, the month is charged, and the same person pays
 * for their apartment in two parts. Without Stripe keys the API uses its stand-in payment page,
 * which returns at once as paid, so the whole flow runs locally. Every run builds a fresh building.
 */

const API = 'http://localhost:3000/api';
const PASSWORD = 'finance-test-password';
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

/** A new manager who owns apartment 1 in a new building of four apartments. */
async function newBuilding(
  request: APIRequestContext,
): Promise<{ buildingId: string; refreshToken: string }> {
  const email = `finance-${test.info().project.name}-${Date.now()}@example.com`;
  await request.post(`${API}/auth/register`, {
    data: { fullName: 'Мария Касиерова', email, password: PASSWORD, acceptedTerms: true },
  });
  const message = await mail.waitFor(email, 'Потвърди');
  const token = decodeURIComponent(message.text.match(/token=([\w%-]+)/)?.[1] ?? '');
  const session = await (
    await request.post(`${API}/auth/verify-email`, { data: { token } })
  ).json();
  const created = await request.post(`${API}/buildings`, {
    headers: { Authorization: `Bearer ${session.accessToken}` },
    data: {
      name: 'Блок „Финанси“',
      city: 'София',
      address: 'ул. Касата 4',
      managementMode: 'TOGETHER',
      entrances: [
        {
          name: 'А',
          floors: 2,
          units: ['1', '2', '3', '4'].map((number, i) => ({
            number,
            floor: Math.floor(i / 2) + 1,
          })),
        },
      ],
      myUnit: { entrance: 'А', number: '1' },
      bankAccount: { holder: 'ЕС ул. Касата 4', iban: 'BG80BNBG96611020345678', bankName: 'ОББ' },
    },
  });
  expect(created.status()).toBe(201);
  // A sign-in of its own for the browser: the refresh token above was already used once.
  const login = await (
    await request.post(`${API}/auth/login`, { data: { email, password: PASSWORD } })
  ).json();
  return { buildingId: (await created.json()).buildingId, refreshToken: login.refreshToken };
}

async function addRule(page: Page, category: string, basis: string, amount: string): Promise<void> {
  await page.getByRole('button', { name: 'Добави перо' }).click();
  await expect(page.getByRole('heading', { name: 'Ново перо' })).toBeVisible();
  await page.getByRole('button', { name: category, exact: true }).click();
  await page.getByRole('button', { name: basis }).click();
  await page.getByLabel('Сума в евро').fill(amount);
  await page.getByRole('button', { name: 'Запази' }).click();
  await expect(page.getByRole('heading', { name: 'Правила за разпределение' })).toBeVisible();
}

test('a manager sets the fees and pays for their apartment in two parts', async ({
  page,
  request,
}) => {
  const { buildingId, refreshToken } = await newBuilding(request);
  await page.addInitScript((token: string) => {
    if (!localStorage.getItem('homevolve.refreshToken'))
      localStorage.setItem('homevolve.refreshToken', token);
  }, refreshToken);

  // Management view: no fees yet.
  await page.goto(`/buildings/${buildingId}/finance?view=management`);
  await expect(page.getByRole('heading', { name: 'Още няма зададени такси' })).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await page.getByRole('link', { name: 'Задай таксите' }).click();

  // Fee rules: 5,00 € per apartment, and 24,00 € for the elevator split between the four apartments.
  await addRule(page, 'Почистване', 'Сума на апартамент', '5,00');
  await addRule(page, 'Асансьор', 'Обща сума, поравно', '24');
  await expect(page.getByText('5,00 € на апартамент', { exact: false })).toBeVisible();
  await expect(page.getByText('24,00 € общо, поравно', { exact: false })).toBeVisible();
  await shot(page, 'fee-rules');

  // The current month is charged at once: 4 × 5 + 24 = 44 €.
  await page.getByRole('button', { name: 'Назад' }).click();
  await expect(page.getByText('0 / 44 €')).toBeVisible();
  await expect(page.getByText('0 от 4 обекта са платили', { exact: false })).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await shot(page, 'finance-management');

  // Personal view: my apartment owes 5 + 6 = 11 €.
  await page.getByRole('tab', { name: 'Личен изглед' }).click();
  await expect(page.getByText('11,00 €').first()).toBeVisible();
  await shot(page, 'finance-personal');
  await page.getByRole('button', { name: 'Плати 11,00 €' }).click();

  // Pay only the cleaning.
  await expect(page.getByRole('heading', { name: 'Плащане' })).toBeVisible();
  await page.getByRole('checkbox', { name: /Асансьор/ }).uncheck();
  await expect(page.getByText('Остава 6,00 €')).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await shot(page, 'payment-partial');
  await page.getByRole('button', { name: 'Плати 5,00 €' }).click();

  // Back from the payment page: confirmed, and 6 € left.
  await expect(page.getByText('Платено 5,00 €')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Плати 6,00 €' })).toBeVisible();
  await page.getByRole('button', { name: 'Плати 6,00 €' }).click();
  await page.getByRole('button', { name: 'Плати 6,00 €' }).click();
  await expect(page.getByRole('heading', { name: 'Всичко е платено' })).toBeVisible();
  await expect(page.getByText('1 от 4 обекта са платили')).toBeVisible();
  await shot(page, 'finance-all-paid');
});
