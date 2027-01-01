import { expect, test } from '@playwright/test';
import { API, expectNoHorizontalOverflow, newBuilding, shot, signInWith } from './finance-helpers';
import { MailCatcher } from './mail-catcher';

/**
 * Cash book (Figma row 9): cash from an apartment with a numbered receipt, an expense without a
 * document, an invoice uploaded twice (duplicate warning) and a reversal. AT14–AT17 in the browser.
 */

const mail = new MailCatcher();
const PDF = Buffer.from('%PDF-1.4 invoice 4182 for the e2e test');

test.beforeAll(() => mail.start());
test.afterAll(() => mail.stop());

test('a manager keeps the cash book', async ({ page, request }) => {
  const fresh = await newBuilding(request, mail, 'cash');
  const feeRule = await request.post(`${API}/condominiums/${fresh.condominiumId}/fee-rules`, {
    headers: { Authorization: `Bearer ${fresh.accessToken}` },
    data: {
      category: 'CLEANING',
      basis: 'PER_UNIT',
      amountCents: 500,
      decision: 'Протокол от тестовото общо събрание, т. 1',
      starts: new Date().toISOString().slice(0, 8) + '01',
    },
  });
  expect(feeRule.status()).toBe(201);
  await signInWith(page, fresh.refreshToken);
  const base = `/buildings/${fresh.buildingId}/finance`;

  // Income in cash for apartment 2 (AT16).
  await page.goto(`${base}?view=management`);
  await expect(page.getByText('Каса · в брой')).toBeVisible();
  await shot(page, 'management-with-cash');
  await page.getByRole('link', { name: 'Приход' }).click();
  await page.getByRole('combobox').selectOption({ label: 'Ап. 2 · Вход А' });
  await expect(page.getByText('Ще бъде издадена разписка № 000001')).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await shot(page, 'cash-income');
  await page.getByRole('button', { name: 'Запиши и издай разписка' }).click();
  await expect(page.getByRole('heading', { name: 'Разписката е записана' })).toBeVisible();
  await expect(page.getByText('№ 000001')).toBeVisible();
  await shot(page, 'receipt');
  await page.getByRole('button', { name: 'Към касовата книга' }).click();
  await expect(page.getByText('5,00 €').first()).toBeVisible();

  // An expense without a document (AT14).
  await page.getByRole('link', { name: 'Разход' }).click();
  // Only 5 € are in the box: it cannot go below zero.
  await page.getByLabel('Сума').fill('35');
  await page.getByLabel('Доставчик или майстор').fill('Георги Колев · ел. техник');
  await page.getByText('Нямам документ').click();
  await page.getByLabel('Причина').fill('Майстор без бележка');
  await page.getByLabel('Телефон на майстора').fill('0888123456');
  await page.getByLabel('Описание').fill('Смяна на ключ в мазето');
  await page.getByRole('button', { name: 'Запиши разхода' }).click();
  await expect(page.getByText(/В касата има 5,00 €/)).toBeVisible();
  await shot(page, 'cash-expense-over-balance');
  await page.getByLabel('Сума').fill('3');
  await page.getByRole('button', { name: 'Запиши разхода' }).click();
  await expect(page.getByText('Майстор без бележка')).toBeVisible();
  await expect(page.getByText('Не е оспорван · записът не е променян')).toBeVisible();
  await shot(page, 'expense-detail');
  const cashExpense = page.url();

  // The same invoice, paid from the bank account, twice gives a warning (AT15).
  for (const attempt of [1, 2]) {
    await page.goto(`${base}/cash/expense?condominium=${fresh.condominiumId}`);
    await page.getByLabel('Сума').fill('120');
    await page.getByRole('button', { name: 'По сметка', exact: true }).click();
    await page.getByLabel('Доставчик или майстор').fill('Електро Сервиз ЕООД');
    await page.getByLabel('ЕИК').fill('204581337');
    await page.getByLabel('№ на документа').fill(`418${attempt}`);
    await page.getByLabel('Фактура или бележка').setInputFiles({
      name: 'Фактура_4182.pdf',
      mimeType: 'application/pdf',
      buffer: PDF,
    });
    await expect(page.getByText('Фактура_4182.pdf')).toBeVisible();
    await page.getByLabel('Описание').fill('Осветление на стълбището');
    await page.getByRole('button', { name: 'Запиши разхода' }).click();
    if (attempt === 2) {
      await expect(page.getByText('Този файл вече е качен към друг разход.')).toBeVisible();
      await shot(page, 'duplicate-warning');
      await page.getByRole('button', { name: 'Запиши въпреки това' }).click();
    }
    await expect(page.getByRole('button', { name: 'Отвори документа' })).toBeVisible();
  }

  // What was paid from the account did not touch the cash: 5 − 3 = 2 €.
  await page.goto(`${base}/cash?condominium=${fresh.condominiumId}`);
  await expect(page.getByText('2,00 €').first()).toBeVisible();
  await expect(page.getByText('Електро Сервиз ЕООД')).toHaveCount(0);

  // A reversal keeps both records (AT17).
  await page.goto(cashExpense);
  await page.getByRole('button', { name: 'Сторнирай' }).click();
  const reasonDialog = page.getByRole('dialog', {
    name: 'Защо сторнираш записа? Причината остава в книгата.',
  });
  await reasonDialog.getByRole('textbox').fill('Грешна сума');
  await reasonDialog.getByRole('button', { name: 'Сторнирай', exact: true }).click();
  await expect(page.getByText('Сторниран: Грешна сума')).toBeVisible();

  await page.goto(`${base}/cash?condominium=${fresh.condominiumId}`);
  await expect(page.getByText('Сторно на Георги Колев')).toBeVisible();
  await expect(page.getByText('5,00 €').first()).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await shot(page, 'cash-book');
});
