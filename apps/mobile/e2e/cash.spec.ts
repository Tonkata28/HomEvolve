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
  await request.post(`${API}/condominiums/${fresh.condominiumId}/fee-rules`, {
    headers: { Authorization: `Bearer ${fresh.accessToken}` },
    data: {
      category: 'CLEANING',
      basis: 'PER_UNIT',
      amountCents: 500,
      starts: new Date().toISOString().slice(0, 8) + '01',
    },
  });
  await signInWith(page, fresh.refreshToken);
  page.on('dialog', (dialog) => dialog.accept('Грешна сума'));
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
  // The receipt is a PDF document now, not a text message. Without a share sheet it opens.
  const opened = page.waitForEvent('popup');
  await page.getByRole('button', { name: 'Сподели разписката (PDF)' }).click();
  expect((await opened).url()).toMatch(/^blob:/);
  await page.getByRole('button', { name: 'Към касовата книга' }).click();
  await expect(page.getByText('5,00 €').first()).toBeVisible();

  // An expense without a document (AT14).
  await page.getByRole('link', { name: 'Разход' }).click();
  await page.getByLabel('Сума').fill('35');
  // The craftsman's name is optional without a document: left empty here.
  await page.getByText('Нямам документ').click();
  await expect(page.getByLabel('Име на майстора (по избор)')).toHaveValue('');
  await page.getByLabel('Причина').fill('Майстор без бележка');
  await page.getByLabel('Телефон на майстора').fill('0888123456');
  await page.getByLabel('Описание').fill('Смяна на ключ в мазето');
  await shot(page, 'cash-expense-no-document');
  await page.getByRole('button', { name: 'Запиши разхода' }).click();
  // Only 5,00 € are in the box: a warning, then the manager goes ahead knowingly.
  await expect(
    page.getByText(
      'В касата има 5,00 €, а разходът е 35,00 €. След него наличността ще е −30,00 €.',
    ),
  ).toBeVisible();
  await shot(page, 'low-cash-warning');
  await page.getByRole('button', { name: 'Запиши въпреки това' }).click();
  await expect(page.getByText('Майстор без бележка')).toBeVisible();
  await expect(page.getByText('Не е оспорван · записът не е променян')).toBeVisible();
  await shot(page, 'expense-detail');

  // The same invoice twice gives a warning (AT15).
  for (const attempt of [1, 2]) {
    await page.goto(`${base}/cash/expense?condominium=${fresh.condominiumId}`);
    await page.getByLabel('Сума').fill('120');
    await page.getByLabel('Доставчик', { exact: true }).fill('Електро Сервиз ЕООД');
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
    // The box is below zero already: each of these asks once more.
    await expect(page.getByText(/^В касата има/)).toBeVisible();
    await page.getByRole('button', { name: 'Запиши въпреки това' }).click();
    await expect(page.getByRole('button', { name: 'Отвори документа' })).toBeVisible();
  }

  // A reversal keeps both records (AT17).
  await page.getByRole('button', { name: 'Сторнирай' }).click();
  await expect(page.getByText('Сторниран: Грешна сума')).toBeVisible();

  await page.goto(`${base}/cash?condominium=${fresh.condominiumId}`);
  await expect(page.getByText('Сторно на Електро Сервиз ЕООД')).toBeVisible();
  await expect(page.getByText('Без документ този месец: 35,00 €')).toBeVisible();
  // 5 in − 35 − 120 (the reversed 120 is back) = −150,00 €.
  await expect(page.getByText('−150,00 €').first()).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await shot(page, 'cash-book');
});

test('a building that already had cash enters its opening balance', async ({ page, request }) => {
  const fresh = await newBuilding(request, mail, 'opening');
  await signInWith(page, fresh.refreshToken);
  page.on('dialog', (dialog) => dialog.accept('Грешна сума'));
  const book = `/buildings/${fresh.buildingId}/finance/cash?condominium=${fresh.condominiumId}`;
  const noDocumentExpense = async (amount: string) => {
    await page.goto(
      `/buildings/${fresh.buildingId}/finance/cash/expense?condominium=${fresh.condominiumId}`,
    );
    await page.getByLabel('Сума').fill(amount);
    await page.getByText('Нямам документ').click();
    await page.getByLabel('Причина').fill('Майстор без бележка');
    await page.getByLabel('Телефон на майстора').fill('0888123456');
    await page.getByLabel('Описание').fill('Крушки за стълбището');
    await page.getByRole('button', { name: 'Запиши разхода' }).click();
  };

  // An empty book offers the opening balance once.
  await page.goto(book);
  await page.getByRole('link', { name: /Въведи началната наличност/ }).click();
  await expect(page.getByRole('heading', { name: 'Начална наличност', exact: true })).toBeVisible();
  await page.getByLabel('Сума в касата').fill('250');
  await page.getByLabel('Бележка (по избор)').fill('Предадени от Иван');
  await expect(page.getByRole('button', { name: 'Поддръжка', exact: true })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  await expectNoHorizontalOverflow(page);
  await shot(page, 'opening-balance');
  await page.getByRole('button', { name: 'Запиши началната наличност' }).click();

  // In the book: the balance, the row, and no offer any more.
  await expect(page.getByRole('heading', { name: 'Касова книга' })).toBeVisible();
  await expect(page.getByText('250,00 €', { exact: true })).toBeVisible();
  await expect(page.getByText('Начална наличност', { exact: true })).toBeVisible();
  await expect(page.getByText('Предадени от Иван · Мария К.')).toBeVisible();
  await expect(page.getByRole('link', { name: /Въведи началната наличност/ })).toHaveCount(0);
  await expectNoHorizontalOverflow(page);
  await shot(page, 'book-with-opening');

  // 20 € out of 250 € is no warning: the expense is saved straight away.
  await noDocumentExpense('20');
  await expect(page.getByText('Не е оспорван · записът не е променян')).toBeVisible();

  // A wrong opening balance is reversed, never edited; then the book offers it again.
  await page.goto(book);
  await page.getByText('Начална наличност', { exact: true }).click();
  await expect(page.getByText('Предадени от Иван', { exact: true })).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await shot(page, 'opening-detail');
  await page.getByRole('button', { name: 'Сторнирай' }).click();
  await expect(page.getByText('Сторнирана: Грешна сума. Можеш да въведеш нова.')).toBeVisible();
  await page.goto(book);
  await expect(page.getByText('Сторно на началната наличност')).toBeVisible();
  await expect(page.getByRole('link', { name: /Въведи началната наличност/ })).toBeVisible();

  // Without it, the low-cash warning points to it.
  await noDocumentExpense('30');
  await expect(
    page.getByText(
      'В касата има −20,00 €, а разходът е 30,00 €. След него наличността ще е −50,00 €.',
    ),
  ).toBeVisible();
  const hint = page.getByRole('link', {
    name: 'Ако в касата е имало пари преди HomEvolve, първо въведи началната наличност.',
    exact: true,
  });
  await expect(hint).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await shot(page, 'low-cash-opening-hint');
  await hint.click();
  await expect(page.getByLabel('Сума в касата')).toBeVisible();
});
