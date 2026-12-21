import { expect, test } from '@playwright/test';

// The screen talks to controlled responses: no account preferences or real subscriptions change.
test('all push categories save independently and building preferences stay separate', async ({
  page,
}) => {
  const user = {
    id: '00000000-0000-4000-8000-000000000001',
    email: 'settings@example.com',
    fullName: 'Test User',
    emailVerified: true,
  };
  const push: Record<string, boolean> = {
    chat: true,
    polls: true,
    meetings: true,
    issues: true,
    finance: true,
    announcements: true,
    requests: true,
    buildings: true,
    email: true,
  };
  const defaults = {
    chat: true,
    polls: true,
    meetings: true,
    issues: true,
    finance: true,
    important: true,
    muteChat: false,
  };
  const buildings: Record<string, typeof defaults> = {
    first: { ...defaults },
    second: { ...defaults },
  };
  let pushSaves = 0;
  await page.addInitScript(() => localStorage.setItem('homevolve.refreshToken', 'test-refresh'));
  await page.routeWebSocket('**/api/ws', (ws) =>
    ws.onMessage(() => ws.send(JSON.stringify({ type: 'ready' }))),
  );
  await page.route('**/api/**', async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (request.method() === 'OPTIONS') {
      await route.fulfill({
        status: 204,
        headers: {
          'Access-Control-Allow-Origin': '*',
          'Access-Control-Allow-Headers': '*',
          'Access-Control-Allow-Methods': '*',
        },
      });
    } else if (path === '/api/auth/refresh') {
      await route.fulfill({
        json: { user, accessToken: 'test-access', refreshToken: 'test-refresh' },
      });
    } else if (path === '/api/profile') {
      await route.fulfill({
        json: {
          ...user,
          phone: null,
          photoUrl: null,
          passwordChangedAt: null,
          buildings: [
            { id: 'first', name: 'Първа сграда', roles: [] },
            { id: 'second', name: 'Втора сграда', roles: [] },
          ],
        },
      });
    } else if (path === '/api/push/config') {
      await route.fulfill({ json: { webPublicKey: null, android: false } });
    } else if (path === '/api/push/preferences') {
      if (request.method() === 'PUT') {
        Object.assign(push, request.postDataJSON());
        pushSaves++;
      }
      await route.fulfill({ json: push });
    } else if (path.startsWith('/api/profile/notifications/')) {
      const id = path.split('/').pop()!;
      if (request.method() === 'PUT') buildings[id] = request.postDataJSON();
      await route.fulfill({ json: buildings[id] });
    } else {
      await route.fulfill({ json: {} });
    }
  });
  await page.goto('/profile/notifications');
  await expect(
    page.getByRole('heading', { name: 'Настройки на известията', exact: true }),
  ).toBeVisible();
  const labels: Record<string, string> = {
    chat: 'Съобщения в чата',
    polls: 'Анкети и срокове',
    meetings: 'Събрания и протоколи',
    issues: 'Сигнали',
    finance: 'Финанси, плащания и напомняния',
    announcements: 'Обявления от управлението',
    requests: 'Заявки за присъединяване',
    buildings: 'Сграда, домова книга и документи',
  };
  for (const [key, label] of Object.entries(labels)) {
    const toggle = page.getByRole('switch', { name: label, exact: true }).first();
    await toggle.click();
    await expect.poll(() => push[key]).toBe(false);
    expect(
      Object.entries(push)
        .filter(([, value]) => !value)
        .map(([name]) => name),
    ).toEqual([key]);
    await expect(toggle).toBeEnabled();
    await toggle.click();
    await expect.poll(() => push[key]).toBe(true);
  }
  expect(pushSaves).toBe(16);
  // Important notifications by e-mail: one switch for the account, saved with the push settings.
  const email = page.getByRole('switch', { name: 'Важни известия по имейл', exact: true });
  await email.click();
  await expect.poll(() => push.email).toBe(false);
  await expect(email).toBeEnabled();
  await email.click();
  await expect.poll(() => push.email).toBe(true);
  expect(pushSaves).toBe(18);
  const chat = page.getByRole('switch', { name: 'Чат и споменавания', exact: true });
  await chat.click();
  await page.getByRole('button', { name: 'Запази', exact: true }).click();
  await expect.poll(() => buildings.first!.chat).toBe(false);
  expect(buildings.second!.chat).toBe(true);
  await page.getByRole('combobox', { name: 'Сграда', exact: true }).selectOption('second');
  await expect(chat).toHaveAttribute('aria-checked', 'true');
  await page.getByRole('combobox', { name: 'Сграда', exact: true }).selectOption('first');
  await expect(chat).toHaveAttribute('aria-checked', 'false');
  await expect(
    page.getByRole('switch', { name: 'Важни съобщения от управлението', exact: true }),
  ).toBeDisabled();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    ),
  ).toBeLessThanOrEqual(0);
});
