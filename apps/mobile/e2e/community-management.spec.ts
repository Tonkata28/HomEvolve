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

/** „Управление на общността“ (Figma 685:2390): what waits, withdrawals, an announcement, moderation. */

const mail = new MailCatcher();

test.beforeAll(() => mail.start());
test.afterAll(() => mail.stop());

test('a manager handles the community', async ({ page, request }) => {
  const fresh = await newBuilding(request, mail, 'hub');
  const georgi = await addNeighbour(request, mail, fresh, 'Георги Петров', '2');
  const headers = { Authorization: `Bearer ${georgi.accessToken}` };

  // Георги reports a signal, asks to withdraw it, and writes something rude in the building chat.
  const issue = await (
    await request.post(`${API}/buildings/${fresh.buildingId}/issues`, {
      headers,
      data: {
        title: 'Шум нощем',
        description: 'Някой тропа след полунощ.',
        entrance: null,
        floor: null,
        photoId: null,
      },
    })
  ).json();
  await request.post(`${API}/issues/${issue.id}/withdrawals`, {
    headers,
    data: { reason: 'Беше еднократно, вече е тихо.' },
  });
  const chats = await (
    await request.get(`${API}/buildings/${fresh.buildingId}/chat`, { headers })
  ).json();
  await request.post(`${API}/chat/conversations/${chats[0].id}/messages`, {
    headers,
    data: { clientId: crypto.randomUUID(), text: 'Груб коментар' },
  });

  await signInWith(page, fresh.refreshToken);
  await page.goto(`/buildings/${fresh.buildingId}/community?view=management`);
  await expect(page.getByRole('heading', { name: 'Управление на общността' })).toBeVisible();
  await expect(page.getByText('1 нов · 0 в процес')).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await shot(page, 'community-management');

  // The withdrawal request, with the full reason (ISSUE03), approved (ISSUE04).
  await page.getByRole('link', { name: /Оттегляне на сигнал/ }).click();
  await expect(page.getByText('Беше еднократно, вече е тихо.')).toBeVisible();
  await page.getByRole('button', { name: 'Одобри' }).click();
  await expect(page.getByText('Няма чакащи заявки.')).toBeVisible();

  // An announcement goes into the building chat.
  await page.goto(`/buildings/${fresh.buildingId}/community?view=management`);
  await page.getByRole('link', { name: 'Обявление' }).click();
  await page.getByLabel('Текст на обявлението').fill('Утре от 9 до 12 ч. няма да има вода.');
  await page.getByRole('button', { name: 'Публикувай' }).click();

  // Moderation: hide the rude message; it stays in history as hidden.
  await page.goto(`/buildings/${fresh.buildingId}/community?view=management`);
  await page.getByRole('link', { name: /Модерация на чата/ }).click();
  await expect(
    page.getByRole('paragraph').filter({ hasText: 'Утре от 9 до 12 ч. няма да има вода.' }),
  ).toBeVisible();
  // The management's menu on a neighbour's message: pin and hide, never edit or delete.
  await page.getByText('Груб коментар').click({ button: 'right' });
  const menu = page.getByRole('menu', { name: 'Действия със съобщението' });
  await expect(menu.getByRole('menuitem')).toHaveText([
    'Отговори',
    'Копирай текста',
    'Закачи',
    'Скрий съобщението',
  ]);
  await menu.getByRole('menuitem', { name: 'Скрий съобщението' }).click();
  await page.getByRole('alertdialog').getByRole('button', { name: 'Скрий съобщението' }).click();
  await expect(page.getByText('Съобщението е скрито от управлението.')).toBeVisible();
  await expect(page.getByText('Груб коментар')).toHaveCount(0);
  await shot(page, 'chat-moderated');
});
