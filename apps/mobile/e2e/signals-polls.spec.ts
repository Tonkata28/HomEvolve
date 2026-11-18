import { expect, test } from '@playwright/test';
import {
  addNeighbour,
  API,
  expectNoHorizontalOverflow,
  newBuilding,
  shot,
  signInWith,
} from './finance-helpers';
import { MailCatcher } from './mail-catcher';

/** Signals with the withdrawal request (ISSUE01–04) and a poll, in the browser. */

const mail = new MailCatcher();

test.beforeAll(() => mail.start());
test.afterAll(() => mail.stop());

test('a resident reports a signal, asks to withdraw it, and votes in a poll', async ({
  browser,
  page,
  request,
}) => {
  const fresh = await newBuilding(request, mail, 'signals');
  const georgi = await addNeighbour(request, mail, fresh, 'Георги Петров', '2');
  const community = `/buildings/${fresh.buildingId}/community`;

  // The manager publishes a poll.
  await signInWith(page, fresh.refreshToken);
  await page.goto(`${community}/polls/new`);
  await page.getByLabel('Въпрос').fill('Да обновим ли осветлението във входа?');
  await page.getByRole('button', { name: '14 дни' }).click();
  await page.getByRole('button', { name: 'Публикувай анкетата' }).click();
  await expect(
    page.getByRole('button', { name: 'Подробности за „Да обновим ли осветлението във входа?“' }),
  ).toBeVisible();

  // Георги, in his own browser.
  const context = await browser.newContext({ viewport: page.viewportSize() ?? undefined });
  const resident = await context.newPage();
  await signInWith(resident, georgi.refreshToken);
  await resident.goto(`${community}?tab=polls`);
  await expect(resident.getByText('Чака твоя глас')).toBeVisible();
  await resident.getByRole('radio', { name: 'Да' }).check();
  await resident.getByRole('button', { name: 'Гласувай' }).click();
  await expect(resident.getByText('Гласувал си')).toBeVisible();
  await expect(resident.getByText('1 · 100%')).toBeVisible();
  await expectNoHorizontalOverflow(resident);
  await shot(resident, 'poll-voted');

  // He reports a signal.
  await resident.goto(`${community}?tab=signals`);
  await resident.getByRole('link', { name: 'Подай сигнал' }).click();
  await resident.getByLabel('Какъв е проблемът?').fill('Вратата не се затваря');
  await resident.getByLabel('Описание').fill('Входната врата остава отворена от сутринта.');
  await resident.getByRole('combobox').selectOption({ label: 'Вход А' });
  await resident.getByRole('button', { name: 'Изпрати сигнала' }).click();
  await expect(resident.getByText('Вратата не се затваря')).toBeVisible();
  await expect(resident.getByRole('button', { name: 'Активни · 1' })).toBeVisible();

  // The manager sees it in real time and starts work on it.
  await page.goto(`${community}?tab=signals`);
  await page.getByRole('button', { name: 'Подробности за „Вратата не се затваря“' }).click();
  await page.getByRole('button', { name: 'В работа' }).click();
  await expect(page.getByText('В обработка')).toBeVisible();

  // Георги asks to withdraw it: 9 characters are not enough, 10 are.
  await resident.getByRole('button', { name: 'Подробности за „Вратата не се затваря“' }).click();
  await resident.getByRole('button', { name: 'Оттегли сигнала' }).click();
  const dialog = resident.getByRole('dialog', { name: 'Оттегляне на сигнал' });
  await dialog.getByLabel('Основание *').fill('123456789');
  await expect(dialog.getByRole('button', { name: 'Изпрати заявка' })).toBeDisabled();
  await dialog.getByLabel('Основание *').fill('Сбърках входа.');
  await shot(resident, 'withdraw-dialog');
  await dialog.getByRole('button', { name: 'Изпрати заявка' }).click();
  await expect(resident.getByText('Заявката е изпратена')).toBeVisible();
  await resident.getByRole('button', { name: 'Разбрах' }).click();
  await expect(resident.getByText('Оттегляне в преглед')).toBeVisible();
  await shot(resident, 'signal-pending');

  // The manager approves (through the API here; the management screen comes with the hub).
  const headers = { Authorization: `Bearer ${fresh.accessToken}` };
  const pending = await (
    await request.get(`${API}/buildings/${fresh.buildingId}/withdrawals`, { headers })
  ).json();
  await request.post(`${API}/withdrawals/${pending[0].id}/approve`, { headers });
  await expect(resident.getByRole('button', { name: 'Активни · 0' })).toBeVisible({
    timeout: 10_000,
  });
  await resident.getByRole('button', { name: 'Приключили' }).click();
  await expect(resident.getByText('Оттеглен')).toBeVisible();
  await context.close();
});
