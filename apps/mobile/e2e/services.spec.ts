import { expect, Page, test } from '@playwright/test';

/** „Услуги“: the categories, firms (samples: the tests have no Google key) and recommendations. */

const DEMO_PASSWORD = 'HomEvolve-Demo-2026';

async function expectNoHorizontalOverflow(page: Page): Promise<void> {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
}

async function openServices(page: Page, email: string): Promise<void> {
  await page.goto('/login');
  await page.getByLabel('Имейл').fill(email);
  await page.getByLabel('Парола', { exact: true }).fill(DEMO_PASSWORD);
  await page.getByRole('button', { name: 'Влез' }).click();
  await page.getByRole('link', { name: /^Блок „Изгрев“/ }).click();
  await page.getByRole('button', { name: 'Отвори менюто „Още“' }).click();
  await page.getByRole('button', { name: 'Услуги' }).click();
  await expect(page.getByRole('heading', { name: 'Услуги' })).toBeVisible();
}

test('every category opens, and the search narrows them', async ({ page }) => {
  await openServices(page, 'sobstvenik@example.com');
  await expect(page.getByText('Фирми и майстори за област Пловдив')).toBeVisible();
  const categories = page.getByRole('main').getByRole('listitem').getByRole('button');
  await expect(categories).toHaveCount(32);
  await expectNoHorizontalOverflow(page);

  for (let i = 0; i < 32; i++) {
    const name = (await categories.nth(i).locator('p').first().innerText()).trim();
    await categories.nth(i).click();
    await expect(page.getByRole('heading', { name, exact: true })).toBeVisible();
    await expect(page.getByText('Примерна фирма „Майстор“')).toBeVisible();
    await expectNoHorizontalOverflow(page);
    await page.goBack();
    await expect(categories).toHaveCount(32);
  }

  await page.getByRole('searchbox').fill('асансьор');
  await expect(categories).toHaveCount(1);
  await page.getByRole('searchbox').fill('няма такова');
  await expect(page.getByText('Няма такава услуга.')).toBeVisible();
});

test('a firm opens with its phone, hours and reviews, and "back" returns to the list', async ({
  page,
}) => {
  await openServices(page, 'sobstvenik@example.com');
  await page.getByRole('button', { name: 'ВиК услуги' }).click();
  await page.getByRole('button', { name: /Примерна фирма „Майстор“/ }).click();
  await expect(page).toHaveURL(/\/services\/PLUMBING\/place\/sample-1$/);
  await expect(page.getByRole('heading', { name: 'Примерна фирма „Майстор“' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Обади се' })).toHaveAttribute('href', /^tel:\d+$/);
  await expect(page.getByRole('heading', { name: 'Работно време' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Отзиви в Google' })).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await page.goBack();
  await expect(page.getByRole('heading', { name: 'ВиК услуги' })).toBeVisible();
});

test('a neighbour recommends someone, changes the stars and takes it down', async ({ page }) => {
  const name = `Майстор ${test.info().project.name} ${Date.now() % 100000}`;
  await openServices(page, 'sobstvenik@example.com');
  await page.getByRole('button', { name: 'Асансьори' }).click();
  await page.getByRole('button', { name: /^Препоръчай майстор или фирма/ }).click();

  const form = page.getByRole('dialog');
  const send = form.getByRole('button', { name: 'Препоръчай' });
  await form.getByLabel('Име на майстора или фирмата').fill(name);
  await form.getByLabel('Телефон').fill(`0888 ${String(Date.now()).slice(-6)}`);
  await expect(send).toBeDisabled(); // no stars yet
  await form.getByRole('radio', { name: '4 от 5' }).click();
  await send.click();
  await expect(form).toBeHidden();

  const card = page.getByRole('article').filter({ hasText: name });
  await expect(card).toContainText('4,0');
  await expect(card).toContainText('От твоята сграда');

  await card.getByRole('button').first().click();
  const sheet = page.getByRole('dialog', { name });
  await sheet.getByRole('radio', { name: '2 от 5' }).click();
  await sheet.getByRole('button', { name: 'Запази оценката' }).click();
  await expect(card).toContainText('2,0');
  await expect(card).toContainText('1 оценка');

  await sheet.getByRole('button', { name: 'Премахни' }).click();
  await page.getByRole('button', { name: 'Премахни' }).last().click();
  await expect(card).toHaveCount(0);
});
