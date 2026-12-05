import { expect, Page, test } from '@playwright/test';

/** The "Сграда" tab (Figma row 5). Uses the demo data. */

const DEMO_PASSWORD = 'HomEvolve-Demo-2026';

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

async function openBuildingTab(page: Page, email: string): Promise<void> {
  await page.goto('/login');
  await page.getByLabel('Имейл').fill(email);
  await page.getByLabel('Парола', { exact: true }).fill(DEMO_PASSWORD);
  await page.getByRole('button', { name: 'Влез' }).click();
  await page.getByRole('link', { name: /^Сграда „Липите“/ }).click();
  await page.getByRole('navigation').getByRole('link', { name: 'Сграда' }).click();
}

test('an owner sees their apartment, its people and the building', async ({ page }) => {
  await openBuildingTab(page, 'sobstvenik@example.com');
  await expect(page.getByRole('heading', { name: 'Моите обекти' })).toBeVisible();
  await expect(page.getByText('Потвърден')).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await shot(page, 'building-mine');

  await page.getByRole('link', { name: /Апартамент 12/ }).click();
  await expect(page.getByText('Вход А · Етаж 4')).toBeVisible();
  await expect(page.getByText('Самостоятелен обект № 12')).toBeVisible();
  await shot(page, 'building-unit');

  await page.getByRole('link', { name: /Хора и домакинства/ }).click();
  await expect(page.getByRole('heading', { name: 'Собственици' })).toBeVisible();
  await expect(page.getByText('Ти', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Покани с линк' })).toBeVisible();
  await shot(page, 'building-people');

  await page.getByRole('link', { name: /Назад: Хора/ }).click();
  await page.getByRole('link', { name: /Назад: Апартамент/ }).click();
  await page.getByRole('link', { name: /За сградата/ }).click();
  await expect(page.getByText('Иван Димитров')).toBeVisible();
  await expect(page.getByText('Домоуправител на Вход А')).toBeVisible();
  await page.getByRole('link', { name: /Структура Входове/ }).click();
  await expect(page.getByRole('heading', { name: 'Структура' })).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await shot(page, 'building-about');
});

test('a manager searches and filters the register of units', async ({ page }) => {
  // Owner of ап. 7 in А and manager of Б: the register shows entrance Б only.
  await openBuildingTab(page, 'upravitel@example.com');
  await page.getByRole('tab', { name: 'Управление' }).click();
  await expect(page.getByRole('heading', { name: 'Управление на сградата' })).toBeVisible();
  await page.getByRole('link', { name: /Регистър на обектите/ }).click();
  await expect(page.getByRole('link', { name: /Апартамент 9/ })).toBeVisible();
  await expect(page.getByRole('link', { name: /Апартамент 7\b/ })).toBeVisible();
  await shot(page, 'building-register');

  await page.getByLabel('Номер, етаж или собственик').fill('11');
  await expect(page.getByRole('link', { name: /Апартамент 11/ })).toBeVisible();
  // Apartment 9 can match the search through a newly approved owner's name.
  await expect(page.getByRole('link', { name: /Апартамент 7\b/ })).toBeHidden();
  await page.getByLabel('Номер, етаж или собственик').fill('');
  await page.getByRole('button', { name: 'За проверка' }).click();
  await expect(page.getByRole('button', { name: 'За проверка' })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  await expectNoHorizontalOverflow(page);
});
