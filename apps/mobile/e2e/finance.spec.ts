import { expect, Page, test } from '@playwright/test';
import { expectNoHorizontalOverflow, newBuilding, shot, signInWith } from './finance-helpers';
import { MailCatcher } from './mail-catcher';

/**
 * Finance (Figma row 6): a manager sets the fees, the month is charged, and the same person pays
 * for their apartment in two parts. Without Stripe keys the API uses its stand-in payment page,
 * which returns at once as paid, so the whole flow runs locally. Every run builds a fresh building.
 */

const mail = new MailCatcher();

test.beforeAll(() => mail.start());
test.afterAll(() => mail.stop());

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
  const { buildingId, refreshToken } = await newBuilding(request, mail, 'finance');
  await signInWith(page, refreshToken);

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

test('the manager sees whose apartment owes, even without a profile', async ({ page }) => {
  // Demo data: in „Липите“ Вход Б, ап. 1 and ап. 2 belong to people from the house book.
  await page.goto('/login');
  await page.getByLabel('Имейл').fill('upravitel@example.com');
  await page.getByLabel('Парола', { exact: true }).fill('HomEvolve-Demo-2026');
  await page.getByRole('button', { name: 'Влез' }).click();
  await page.getByRole('link', { name: /Сграда „Липите“/ }).click();
  await expect(page).toHaveURL(/\/buildings\/[\w-]+/);
  const buildingId = page.url().match(/buildings\/([\w-]+)/)![1];
  await page.goto(`/buildings/${buildingId}/finance?view=management`);
  await expect(page.getByText('Ап. 2 · Вход Б', { exact: true })).toBeVisible();
  await expect(page.getByText('Антонио Симеонов', { exact: true })).toBeVisible();
  await expect(page.getByText(/ · без профил$/).first()).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await shot(page, 'unpaid-with-owners');
});
