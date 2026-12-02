import { expect, Page, test } from '@playwright/test';

const id = '00000000-0000-4000-8000-000000000128';
const base = {
  meetingId: id,
  buildingId: '',
  startsAt: '2026-12-08T16:00:00Z',
  opensAt: '2026-12-08T15:00:00Z',
  serverNow: '2026-12-08T15:00:00Z',
  startedAt: null,
  endedAt: null,
  state: 'WAITING',
  configured: true,
  canHost: false,
  canJoin: true,
  agenda: ['Ремонт на покрива', 'Бюджет за следващата година'],
};
async function login(page: Page) {
  await page.goto('/login');
  await page.getByLabel('Имейл').fill('sobstvenik@example.com');
  await page.getByLabel('Парола', { exact: true }).fill('HomEvolve-Demo-2026');
  await page.getByRole('button', { name: 'Влез', exact: true }).click();
  await page.getByRole('link', { name: /Сграда „Липите“/ }).click();
  const buildingId = new URL(page.url()).pathname.split('/')[2];
  if (!buildingId) throw new Error('Missing building');
  return buildingId;
}

test('before the admission window no video controls or join action are offered', async ({
  page,
}) => {
  const buildingId = await login(page);
  await page.route(`**/api/meetings/${id}/room`, (route) =>
    route.fulfill({ json: { ...base, buildingId, state: 'SCHEDULED', canJoin: false } }),
  );
  await page.goto(`/buildings/${buildingId}/community/meetings/${id}/room`);
  await expect(page.getByText(/Достъп от .*17:00/)).toBeVisible();
  await expect(page.getByRole('button', { name: 'Присъедини се', exact: true })).toHaveCount(0);
  await expect(page.getByText('Ремонт на покрива', { exact: true })).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    ),
  ).toBeLessThanOrEqual(0);
  await page.screenshot({ path: test.info().outputPath('before-window.png'), fullPage: true });
});

test('the prejoin screen shows the agenda and does not send a join automatically', async ({
  page,
}) => {
  const buildingId = await login(page);
  let joins = 0;
  await page.route(`**/api/meetings/${id}/room`, (route) =>
    route.fulfill({ json: { ...base, buildingId } }),
  );
  await page.route(`**/api/meetings/${id}/room/join`, async (route) => {
    joins++;
    await route.abort();
  });
  await page.goto(`/buildings/${buildingId}/community/meetings/${id}/room`);
  await expect(page.getByText('Провери камерата и микрофона', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Присъедини се', exact: true })).toBeEnabled();
  await expect(page.getByRole('button', { name: 'Започни събранието', exact: true })).toHaveCount(
    0,
  );
  expect(joins).toBe(0);
  const viewport = page.viewportSize();
  if (viewport && viewport.width <= 540 && viewport.height >= 700) {
    await expect(page.getByRole('button', { name: 'Присъедини се', exact: true })).toBeInViewport({
      ratio: 1,
    });
  }
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    ),
  ).toBeLessThanOrEqual(0);
  await page.screenshot({ path: test.info().outputPath('prejoin.png'), fullPage: true });
});

test('the organizer explicitly starts and ends the meeting', async ({ page }) => {
  const buildingId = await login(page);
  let state = { ...base, buildingId, canHost: true, serverNow: '2026-12-08T16:00:00Z' };
  let endings = 0;
  await page.route(`**/api/meetings/${id}/room`, (route) => route.fulfill({ json: state }));
  await page.route(`**/api/meetings/${id}/room/start`, async (route) => {
    state = { ...state, state: 'LIVE' };
    await route.fulfill({ json: state });
  });
  await page.route(`**/api/meetings/${id}/room/end`, async (route) => {
    endings++;
    state = { ...state, state: 'ENDED', canJoin: false };
    await route.fulfill({ json: state });
  });
  await page.goto(`/buildings/${buildingId}/community/meetings/${id}/room`);
  await page.getByRole('button', { name: 'Започни събранието', exact: true }).click();
  await expect(page.getByText('Събранието е в ход', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Приключи за всички', exact: true }).click();
  await expect(
    page.getByText('Да приключим ли събранието за всички участници?', { exact: true }),
  ).toBeVisible();
  expect(endings).toBe(0);
  await page
    .getByRole('alertdialog')
    .getByRole('button', { name: 'Приключи за всички', exact: true })
    .click();
  await expect(page.getByText('Събранието приключи', { exact: true })).toBeVisible();
  expect(endings).toBe(1);
});

test('building chat opens in the meeting, composes a message and closes without navigation', async ({
  page,
}) => {
  const t0 = Date.now();
  const log: string[] = [];
  page.on('request', (r) => {
    if (r.url().includes('/api/'))
      log.push(`${Date.now() - t0}ms > ${r.method()} ${new URL(r.url()).pathname}`);
  });
  page.on('response', (r) => {
    if (r.url().includes('/api/'))
      log.push(
        `${Date.now() - t0}ms < ${r.status()} ${r.request().method()} ${new URL(r.url()).pathname}`,
      );
  });
  page.on('console', (m) => log.push(`${Date.now() - t0}ms console.${m.type()}: ${m.text()}`));
  page.on('pageerror', (e) => log.push(`${Date.now() - t0}ms pageerror: ${e.message}`));
  (globalThis as { __dbg?: () => Promise<void> }).__dbg = async () => {
    console.log('==== DEBUG LOG ====\n' + log.join('\n'));
    console.log(
      '==== DIALOG ====\n' +
        (await page
          .locator('body')
          .ariaSnapshot()
          .catch((e) => String(e))),
    );
  };
  const buildingId = await login(page);
  await page.route(`**/api/meetings/${id}/room`, (route) =>
    route.fulfill({ json: { ...base, buildingId } }),
  );
  // The sent message exists only in this mock, so every later load of the messages (a realtime
  // nudge, a reconnect) must return it too, or a refetch replaces the cache and it disappears.
  let sends = 0;
  const sent: Record<string, unknown>[] = [];
  await page.route('**/api/chat/conversations/*/messages*', async (route) => {
    const conversationId = new URL(route.request().url()).pathname.split('/')[4];
    if (route.request().method() === 'GET') {
      const response = await route.fetch();
      const loaded = (await response.json()) as Record<string, unknown>[];
      const mine = sent.filter((m) => m.conversationId === conversationId);
      return route.fulfill({ response, json: [...loaded, ...mine] });
    }
    if (route.request().method() !== 'POST') return route.continue();
    sends++;
    const data = route.request().postDataJSON();
    const message = {
      id: crypto.randomUUID(),
      conversationId,
      clientId: data.clientId,
      senderId: null,
      senderName: 'Тест',
      mine: true,
      kind: 'TEXT',
      text: data.text,
      attachment: null,
      hidden: false,
      createdAt: new Date().toISOString(),
    };
    sent.push(message);
    await route.fulfill({ status: 201, json: message });
  });
  const roomUrl = `/buildings/${buildingId}/community/meetings/${id}/room`;
  await page.goto(roomUrl);
  const count = page.context().pages().length;
  const open = page.getByRole('button', { name: 'Чат на сградата', exact: true });
  await open.click();
  const chat = page.getByRole('dialog', { name: 'Чат на сградата', exact: true });
  await expect(chat).toBeVisible();
  await chat
    .getByRole('textbox', { name: 'Напиши съобщение...', exact: true })
    .fill('Тест на вградения чат');
  await chat.getByRole('button', { name: 'Изпрати', exact: true }).click();
  try {
    await expect(chat.getByText('Тест на вградения чат', { exact: true })).toBeVisible();
  } catch (error) {
    await (globalThis as { __dbg?: () => Promise<void> }).__dbg?.();
    throw error;
  }
  expect(sends).toBe(1);
  await chat.getByRole('button', { name: 'Затвори чата', exact: true }).click();
  await expect(chat).toHaveCount(0);
  await expect(page).toHaveURL(new RegExp(roomUrl + '$'));
  expect(page.context().pages()).toHaveLength(count);
  await open.click();
  await expect(chat).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(chat).toHaveCount(0);
  await expect(open).toBeFocused();
  // Reloads of the messages can still be in flight; end the mock without failing them.
  await page.unrouteAll({ behavior: 'ignoreErrors' });
});
