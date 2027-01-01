import { expect, type Locator, type Page, test } from '@playwright/test';
import {
  addNeighbour,
  expectNoHorizontalOverflow,
  newBuilding,
  shot,
  signInWith,
} from './finance-helpers';
import { MailCatcher } from './mail-catcher';

/**
 * Community chat (Figma row 7): the building chat in real time between two browsers, a direct
 * chat started from Contacts, the context and overflow menus, in-chat search and a new group.
 */

const mail = new MailCatcher();

/** Opens a message's menu: a held finger on a phone, a right-click on a computer. */
async function holdMessage(page: Page, text: string) {
  await hold(page, page.locator('[id^="m-"]').filter({ hasText: text }).last());
}

/** Holds a finger on something on a phone; right-clicks it on a computer. */
async function hold(page: Page, bubble: Locator) {
  if (!test.info().project.use.hasTouch) {
    await bubble.click({ button: 'right' });
    return;
  }
  const box = (await bubble.boundingBox())!;
  const at = { clientX: box.x + box.width / 2, clientY: box.y + box.height / 2 };
  await bubble.dispatchEvent('pointerdown', {
    ...at,
    button: 0,
    pointerType: 'touch',
    isPrimary: true,
  });
  await page.waitForTimeout(650);
  await bubble.dispatchEvent('pointerup', {
    ...at,
    button: 0,
    pointerType: 'touch',
    isPrimary: true,
  });
}

test.beforeAll(() => mail.start());
test.afterAll(() => mail.stop());

test('neighbours chat in real time', async ({ browser, page, request }) => {
  const fresh = await newBuilding(request, mail, 'chat');
  const georgi = await addNeighbour(request, mail, fresh, 'Георги Петров', '2');
  await addNeighbour(request, mail, fresh, 'Елена Стоянова', '3');
  await signInWith(page, fresh.refreshToken);
  const community = `/buildings/${fresh.buildingId}/community`;

  // Георги in his own browser, already in the building chat.
  const other = await browser.newContext({ viewport: page.viewportSize() ?? undefined });
  const georgiPage = await other.newPage();
  await signInWith(georgiPage, georgi.refreshToken);
  await georgiPage.goto(community);
  await georgiPage.getByRole('button', { name: /^Общ чат на сградата/ }).click();
  await expect(georgiPage.getByText('Начало на разговора')).toBeVisible();

  // The manager writes; Георги sees it without reloading (WebSocket).
  await page.goto(community);
  await expect(page.getByRole('heading', { name: 'Разговори' })).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await shot(page, 'chat-list');
  await page.getByRole('button', { name: /^Общ чат на сградата/ }).click();
  const send = page.getByRole('button', { name: 'Изпрати' });
  await expect(send).toBeDisabled();
  await page.getByLabel('Напиши съобщение...').fill('Добре дошли в общия чат!');
  await send.click();
  // On a computer the list beside the conversation shows the same text, first in the page.
  await expect(page.getByText('Добре дошли в общия чат!').last()).toBeVisible();
  await expect(georgiPage.getByText('Добре дошли в общия чат!').last()).toBeVisible({
    timeout: 10_000,
  });
  await shot(georgiPage, 'chat-realtime');

  // Holding a neighbour's message (right-click on a computer) offers only what is allowed:
  // a neighbour in the building chat answers and copies, but does not pin.
  await holdMessage(georgiPage, 'Добре дошли в общия чат!');
  const theirs = georgiPage.getByRole('menu', { name: 'Действия със съобщението' });
  await expect(theirs.getByRole('menuitem')).toHaveText(['Отговори', 'Копирай текста']);
  await shot(georgiPage, 'chat-message-menu-other');
  await theirs.getByRole('menuitem', { name: 'Отговори' }).click();
  await expect(georgiPage.getByText('Отговор на Мария Касиерова')).toBeVisible();
  await georgiPage.getByLabel('Напиши съобщение...').fill('Благодаря!');
  await georgiPage.getByRole('button', { name: 'Изпрати' }).click();
  const answer = georgiPage.locator('[id^="m-"]').filter({ hasText: 'Благодаря!' });
  await expect(
    answer.getByRole('button', { name: 'Покажи съобщението, на което е отговорът' }),
  ).toContainText('Добре дошли в общия чат!');
  await expect(page.locator('[id^="m-"]').filter({ hasText: 'Благодаря!' })).toContainText(
    'Мария Касиерова',
    { timeout: 10_000 },
  );

  // My own message, as the manager: answer, copy, edit, pin and delete.
  await page.getByLabel('Напиши съобщение...').fill('Събранието е в четвъртък');
  await send.click();
  await holdMessage(page, 'Събранието е в четвъртък');
  const mine = page.getByRole('menu', { name: 'Действия със съобщението' });
  await expect(mine.getByRole('menuitem')).toHaveText([
    'Отговори',
    'Копирай текста',
    'Редактирай',
    'Закачи',
    'Изтрий съобщението',
  ]);
  await shot(page, 'chat-message-menu-mine');
  await mine.getByRole('menuitem', { name: 'Редактирай' }).click();
  await expect(page.getByText('Редактиране на съобщение')).toBeVisible();
  await page.getByLabel('Напиши съобщение...').fill('Събранието е в петък');
  await page.getByRole('button', { name: 'Запази' }).click();
  await expect(page.getByText('Събранието е в петък').last()).toBeVisible();
  await expect(
    georgiPage.locator('[id^="m-"]').filter({ hasText: 'Събранието е в петък' }),
  ).toContainText('редактирано', { timeout: 10_000 });

  // Pinned by the manager: everyone sees it under the header.
  await holdMessage(page, 'Събранието е в петък');
  await mine.getByRole('menuitem', { name: 'Закачи' }).click();
  await expect(page.getByText('Съобщението е закачено за всички.')).toBeVisible();
  await georgiPage.reload();
  await expect(georgiPage.getByText(/^Закачено съобщение/)).toBeVisible();

  // Deleting leaves a note for everyone and takes the pinned message down.
  await holdMessage(page, 'Събранието е в петък');
  await mine.getByRole('menuitem', { name: 'Изтрий съобщението' }).click();
  await page.getByRole('alertdialog').getByRole('button', { name: 'Изтрий съобщението' }).click();
  await expect(page.getByText('Съобщението е изтрито.').last()).toBeVisible();
  await expect(page.getByText('Събранието е в петък')).toHaveCount(0);
  await expect(georgiPage.getByText('Съобщението е изтрито.').last()).toBeVisible({
    timeout: 10_000,
  });

  // Георги answers privately, starting from Contacts (the chat exists only after the first message).
  await georgiPage.getByRole('button', { name: 'Назад' }).click();
  await georgiPage.getByRole('main').getByRole('link', { name: 'Контакти', exact: true }).click();
  await georgiPage.getByRole('button', { name: /Мария Касиерова/ }).click();
  await georgiPage.getByRole('button', { name: 'Напиши съобщение' }).click();
  await georgiPage.getByLabel('Напиши съобщение...').fill('Здравей! Кога е събранието?');
  await georgiPage.getByRole('button', { name: 'Изпрати' }).click();
  await expect(georgiPage).toHaveURL(/\/chat\/[0-9a-f-]{36}$/);
  await other.close();

  // The manager sees an unread direct chat; mutes it and searches inside it.
  await page.getByRole('button', { name: 'Назад' }).click();
  const row = page.getByRole('button', { name: /Георги Петров, 1 непрочетени/ });
  await expect(row).toBeVisible({ timeout: 10_000 });
  await row.click({ button: 'right' });
  await expect(page.getByRole('menu')).toBeVisible();
  await shot(page, 'chat-context-menu');
  await page.getByRole('menuitem', { name: 'Закачи' }).click();
  await expect(page.getByLabel('Закачен')).toBeVisible();
  await page.getByRole('button', { name: /^Георги Петров/ }).click();
  await expect(page.getByText('Здравей! Кога е събранието?').last()).toBeVisible();
  await page.getByRole('button', { name: 'Още действия' }).click();
  await page.getByRole('menuitem', { name: 'Заглуши известията' }).click();
  await page.getByRole('menuitem', { name: '8 часа' }).click();
  await expect(page.getByText('Известията са заглушени.')).toBeVisible();
  await page.getByRole('button', { name: 'Още действия' }).click();
  await page.getByRole('menuitem', { name: 'Търси в съобщенията' }).click();
  await page.getByLabel('Търси в съобщенията...').fill('събранието');
  await expect(page.getByText('1 от 1')).toBeVisible();
  await shot(page, 'chat-search');
  await page.getByRole('button', { name: 'Затвори' }).first().click();
  await page
    .getByRole('button', { name: /^Георги Петров$/ })
    .last()
    .click();
  await expect(page.getByRole('dialog', { name: 'Информация за чата' })).toBeVisible();
  await page.waitForTimeout(400); // the panel slides in
  const panel = await page.getByRole('dialog', { name: 'Информация за чата' }).boundingBox();
  expect(panel!.x + panel!.width).toBeLessThanOrEqual(page.viewportSize()!.width + 1);
  await shot(page, 'chat-info');
  await page.keyboard.press('Escape');

  // A group needs two neighbours besides me.
  await page.goto(`${community}/groups/new`);
  const next = page.getByRole('button', { name: 'Напред →' });
  await expect(next).toBeDisabled();
  await page.getByRole('button', { name: 'Добави Георги Петров' }).click();
  await page.getByRole('button', { name: 'Добави Елена Стоянова' }).click();
  await shot(page, 'group-members');
  await next.click();
  await page.getByLabel('Име на групата *').fill('Вход А');
  await page.getByRole('button', { name: 'Създай група' }).click();
  await expect(page.getByText('3 участници')).toBeVisible();
  await expectNoHorizontalOverflow(page);
});

test('neighbours tag each other with @ and react to messages', async ({
  browser,
  page,
  request,
}) => {
  const fresh = await newBuilding(request, mail, 'tags');
  const georgi = await addNeighbour(request, mail, fresh, 'Георги Петров', '2');
  await addNeighbour(request, mail, fresh, 'Елена Стоянова', '3');
  await signInWith(page, fresh.refreshToken);
  const community = `/buildings/${fresh.buildingId}/community`;

  const other = await browser.newContext({ viewport: page.viewportSize() ?? undefined });
  const georgiPage = await other.newPage();
  await signInWith(georgiPage, georgi.refreshToken);
  await georgiPage.goto(community);
  await georgiPage.getByRole('button', { name: /^Общ чат на сградата/ }).click();
  await expect(georgiPage.getByText('Начало на разговора')).toBeVisible();

  // „@“ and the start of a name offers the neighbours (and, to the management, everyone); choosing one writes the full name.
  await page.goto(community);
  await page.getByRole('button', { name: /^Общ чат на сградата/ }).click();
  const field = page.getByLabel('Напиши съобщение...');
  await field.click();
  await field.pressSequentially('Здравейте, @');
  const suggestions = page.getByRole('listbox', { name: 'Кого да отбележиш' });
  await expect(suggestions.getByRole('option')).toHaveText([
    /^@всички/,
    /Георги Петров$/,
    /Елена Стоянова$/,
  ]);
  await field.pressSequentially('пет');
  await expect(suggestions.getByRole('option')).toHaveText([/Георги Петров$/]);
  await shot(page, 'chat-mention-suggestions');
  await suggestions.getByRole('button', { name: 'Георги Петров' }).click();
  await expect(field).toHaveValue('Здравейте, @Георги Петров ');
  await expect(suggestions).toHaveCount(0);
  await field.pressSequentially('ела довечера');
  await page.getByRole('button', { name: 'Изпрати' }).click();

  // The tag is marked in the bubble; Георги's own copy stands out.
  const sent = page.locator('[id^="m-"]').filter({ hasText: 'ела довечера' });
  await expect(sent.locator('[data-mention="Георги Петров"]')).toHaveText('@Георги Петров');
  const received = georgiPage.locator('[id^="m-"]').filter({ hasText: 'ела довечера' });
  await expect(received).toHaveAttribute('data-mentions-me', 'true', { timeout: 10_000 });
  await shot(georgiPage, 'chat-mention-received');

  // Георги reacts from the message's menu; the manager sees it without reloading.
  await holdMessage(georgiPage, 'ела довечера');
  const menu = georgiPage.getByRole('menu', { name: 'Действия със съобщението' });
  await expect(menu.getByRole('group', { name: 'Реагирай' }).getByRole('button')).toHaveCount(6);
  await shot(georgiPage, 'chat-reaction-menu');
  await menu.getByRole('button', { name: 'Реагирай с 👍' }).click();
  const mineOnGeorgi = georgiPage.getByRole('button', {
    name: /^👍, 1 реакция, включително твоята/,
  });
  await expect(mineOnGeorgi).toBeVisible();
  const onManager = page.getByRole('button', { name: /^👍, 1 реакция\. Натисни, за да добавиш/ });
  await expect(onManager).toBeVisible({ timeout: 10_000 });
  await expect(onManager).toHaveAttribute('title', '👍 · Георги Петров');

  // The manager adds the same one by tapping it: two now.
  await onManager.click();
  await expect(
    page.getByRole('button', { name: /^👍, 2 реакции, включително твоята/ }),
  ).toBeVisible();
  await expect(georgiPage.getByRole('button', { name: /^👍, 2 реакции/ })).toBeVisible({
    timeout: 10_000,
  });
  await shot(page, 'chat-reactions');
  await expectNoHorizontalOverflow(page);

  // Another choice replaces Георги's; tapping it again takes it back.
  await holdMessage(georgiPage, 'ела довечера');
  await menu.getByRole('button', { name: 'Реагирай с ❤️' }).click();
  const heart = georgiPage.getByRole('button', { name: /^❤️, 1 реакция, включително твоята/ });
  await expect(heart).toBeVisible();
  await expect(georgiPage.getByRole('button', { name: /^👍, 1 реакция\./ })).toBeVisible();
  await heart.click();
  await expect(georgiPage.getByRole('button', { name: /^❤️/ })).toHaveCount(0);

  // Holding a reaction lists who reacted with what.
  await hold(page, page.getByRole('button', { name: /^👍, 1 реакция, включително твоята/ }));
  const who = page.getByRole('menu', { name: 'Кой е реагирал' });
  await expect(who.getByRole('listitem')).toHaveText([/Мария Касиерова.*👍/]);
  await shot(page, 'chat-who-reacted');
  await page.keyboard.press('Escape');
  await expect(who).toHaveCount(0);

  // Two quick taps on a phone: 👍 (on a computer, from the menu again).
  const bubble = georgiPage.locator('[id^="m-"]').filter({ hasText: 'ела довечера' });
  if (test.info().project.use.hasTouch) {
    await bubble.tap();
    await bubble.tap();
  } else {
    await holdMessage(georgiPage, 'ела довечера');
    await menu.getByRole('button', { name: 'Реагирай с 👍' }).click();
  }
  await expect(
    georgiPage.getByRole('button', { name: /^👍, 2 реакции, включително твоята/ }),
  ).toBeVisible();

  // While Георги writes, the manager sees it under the chat's name.
  await georgiPage.getByLabel('Напиши съобщение...').pressSequentially('Идвам');
  await expect(page.getByText('Георги Петров пише…')).toBeVisible({ timeout: 10_000 });
  await shot(page, 'chat-typing');
  await expect(page.getByText('Георги Петров пише…')).toHaveCount(0, { timeout: 10_000 });

  // The management may tag everyone in the building chat.
  await field.pressSequentially('@вс');
  await expect(suggestions.getByRole('option')).toHaveText([/@всички/]);
  await suggestions.getByRole('option').first().getByRole('button').click();
  await field.pressSequentially('утре спира водата');
  await page.getByRole('button', { name: 'Изпрати' }).click();
  await expect(
    georgiPage.locator('[id^="m-"]').filter({ hasText: 'утре спира водата' }),
  ).toHaveAttribute('data-mentions-me', 'true', { timeout: 10_000 });

  // The bells: Георги was mentioned; the manager hears about the reaction.
  await georgiPage.goto('/notifications');
  await expect(georgiPage.getByText('Мария Касиерова те спомена').first()).toBeVisible();
  await other.close();
  await page.goto('/notifications');
  await expect(
    page.getByText('Георги Петров реагира с 👍 на съобщението ти', { exact: true }),
  ).toBeVisible();
});
