import { expect, test } from '@playwright/test';
import {
  addNeighbour,
  expectNoHorizontalOverflow,
  newBuilding,
  shot,
  signInWith,
} from './finance-helpers';
import { MailCatcher } from './mail-catcher';

/**
 * Meetings (Figma 684:1473) and the protocol assistant (MEET01–MEET05). Publishing needs the
 * meeting to be over, so it is covered by the API tests; here the draft, the DOCX and the PDF.
 */

const mail = new MailCatcher();

test.beforeAll(() => mail.start());
test.afterAll(() => mail.stop());

test('a manager plans a meeting and drafts the protocol with the assistant', async ({
  browser,
  page,
  request,
}) => {
  const fresh = await newBuilding(request, mail, 'meetings');
  const georgi = await addNeighbour(request, mail, fresh, 'Георги Петров', '2');
  const community = `/buildings/${fresh.buildingId}/community`;
  const date = new Date(Date.now() + 7 * 86_400_000).toISOString().slice(0, 10);

  await signInWith(page, fresh.refreshToken);
  await page.goto(`${community}?tab=meetings`);
  await expect(page.getByText('Няма насрочено събрание')).toBeVisible();
  await page.getByRole('link', { name: 'Насрочи събрание' }).click();
  await page.getByLabel('Дата', { exact: true }).fill(date);
  await page.getByLabel('Място').fill('Фоайе, вход А');
  await page.getByRole('textbox', { name: 'Точка 1' }).fill('Ремонт на покрива');
  await page.getByRole('button', { name: 'Добави точка' }).click();
  await page.getByRole('textbox', { name: 'Точка 2' }).fill('Бюджет за 2027 г.');
  await page.getByRole('button', { name: 'Насрочи', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Предстоящо събрание' })).toBeVisible();
  await expect(page.getByText('1. Ремонт на покрива')).toBeVisible();

  // Георги sees it and says he will come.
  const context = await browser.newContext({ viewport: page.viewportSize() ?? undefined });
  const resident = await context.newPage();
  await signInWith(resident, georgi.refreshToken);
  await resident.goto(`${community}?tab=meetings`);
  await resident.getByRole('button', { name: 'Ще присъствам' }).click();
  await expect(resident.getByRole('button', { name: 'Ще присъствам' })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  await expectNoHorizontalOverflow(resident);
  await shot(resident, 'meeting-upcoming');
  await context.close();

  // The protocol assistant: answers in, a draft out.
  await page.reload();
  await expect(page.getByText('1 ще присъстват · 0 няма да присъстват')).toBeVisible();
  await page.getByRole('link', { name: 'Протоколен асистент' }).click();
  await page.getByLabel('Кой председателства?').fill('Мария Касиерова');
  await page.getByLabel('Кой води протокола?').fill('Георги Петров');
  await page.getByLabel('Колко души присъстват?').fill('3');
  const roof = page.locator('section', { hasText: 'Точка 1: Ремонт на покрива' });
  await roof.getByLabel('Какво беше обсъдено?').fill('Оферти от три фирми.');
  await roof
    .getByRole('radiogroup', { name: 'Предложено ли е решение?' })
    .getByRole('radio', { name: 'Да' })
    .click();
  await roof.getByLabel('Предложението').fill('Ремонт с „Покрив“ ЕООД.');
  await roof
    .getByRole('radiogroup', { name: 'Гласувано ли е?' })
    .getByRole('radio', { name: 'Да' })
    .click();
  await roof.getByLabel('„За“').fill('3');
  const budget = page.locator('section', { hasText: 'Точка 2: Бюджет за 2027 г.' });
  await budget
    .getByRole('radiogroup', { name: 'Обсъдена ли е точката?' })
    .getByRole('radio', { name: 'Не' })
    .click();
  await shot(page, 'protocol-assistant');
  await page.getByRole('button', { name: 'Запази чернова' }).click();
  await expect(page.getByText('Черновата е запазена (версия 1).')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Публикувай протокола' })).toBeDisabled();

  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Изтегли DOCX' }).click();
  expect((await download).suggestedFilename()).toMatch(/^protokol-.*\.docx$/);
  const popup = page.waitForEvent('popup');
  await page.getByRole('button', { name: 'Виж PDF' }).click();
  // Headless Chromium has no PDF viewer (it saves the file instead), so only the new window is checked.
  expect(await popup).toBeTruthy();
  await expectNoHorizontalOverflow(page);
});
