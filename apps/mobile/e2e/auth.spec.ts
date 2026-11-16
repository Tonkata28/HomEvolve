import { expect, Page, test } from '@playwright/test';
import { MailCatcher } from './mail-catcher';

/**
 * Sign-in flows, end to end: real app, real API, real database, real e-mails.
 * Screenshots land in test-results/ and are compared by eye with design/final-screens-2026-11-15/.
 */

const mail = new MailCatcher();
const PASSWORD = 'correct-horse-battery';

test.beforeAll(() => mail.start());
test.afterAll(() => mail.stop());

/** A different address per test and per viewport, so runs never collide. */
function uniqueEmail(label: string): string {
  return `${label}-${test.info().project.name}-${Date.now()}@example.com`;
}

async function shot(page: Page, name: string): Promise<void> {
  await page.screenshot({ path: test.info().outputPath(`${name}.png`), fullPage: true });
}

/** Nothing may stick out of the screen sideways at any width. */
async function expectNoHorizontalOverflow(page: Page): Promise<void> {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
}

async function fillRegistration(page: Page, email: string): Promise<void> {
  await page.getByLabel('Име и фамилия').fill('Мария Иванова');
  await page.getByLabel('Имейл').fill(email);
  await page.getByLabel('Парола', { exact: true }).fill(PASSWORD);
  await page.getByLabel('Повтори паролата').fill(PASSWORD);
}

test('login screen matches the design and shows field errors', async ({ page }) => {
  await page.goto('/login');
  await expect(page.getByRole('heading', { name: 'Вход' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Google' })).toBeVisible();
  await document_fonts_ready(page);
  await expectNoHorizontalOverflow(page);
  await shot(page, 'login');

  await page.getByRole('button', { name: 'Влез' }).click();
  await expect(page.getByText('Въведи имейл')).toBeVisible();
  await expect(page.getByText('Въведи парола', { exact: true }).last()).toBeVisible();
});

test('wrong password shows the message from the design', async ({ page }) => {
  await page.goto('/login');
  await page.getByLabel('Имейл').fill('maria.ivanova@abv.bg');
  await page.getByLabel('Парола', { exact: true }).fill('wrong-password');
  await page.getByRole('button', { name: 'Влез' }).click();

  await expect(page.getByText('Грешен имейл или парола')).toBeVisible();
  await expect(page.getByLabel('Парола', { exact: true })).toHaveAttribute('aria-invalid', 'true');
  await document_fonts_ready(page);
  await shot(page, 'login-wrong-password');
});

test('registration validates the form before sending anything', async ({ page }) => {
  await page.goto('/register');
  await document_fonts_ready(page);
  await expectNoHorizontalOverflow(page);
  await shot(page, 'register');

  await page.getByLabel('Име и фамилия').fill('Мария Иванова');
  await page.getByLabel('Имейл').fill('maria.ivanova@abv');
  await page.getByLabel('Парола', { exact: true }).fill(PASSWORD);
  await page.getByLabel('Повтори паролата').fill('something-else');
  await page.getByRole('button', { name: 'Създай профил' }).click();

  await expect(page.getByText('Невалиден имейл')).toBeVisible();
  await expect(page.getByText('Паролите не съвпадат')).toBeVisible();
  await expect(page.getByText('Нужно е съгласие с условията')).toBeVisible();
  await expect(page).toHaveURL(/\/register$/);
  await shot(page, 'register-errors');
});

test('register, confirm by e-mail link, sign out and sign in again', async ({ page, context }) => {
  const email = uniqueEmail('maria');

  await page.goto('/register');
  await fillRegistration(page, email);
  await page.getByRole('checkbox').check();
  await page.getByRole('button', { name: 'Създай профил' }).click();

  await expect(page.getByRole('heading', { name: 'Потвърди имейла си' })).toBeVisible();
  await expect(page.getByText(email)).toBeVisible();
  await document_fonts_ready(page);
  await expectNoHorizontalOverflow(page);
  await shot(page, 'verify-email-sent');

  // Signing in before confirming is refused.
  const early = await context.newPage();
  await early.goto('/login');
  await early.getByLabel('Имейл').fill(email);
  await early.getByLabel('Парола', { exact: true }).fill(PASSWORD);
  await early.getByRole('button', { name: 'Влез' }).click();
  await expect(early.getByText('Имейлът още не е потвърден')).toBeVisible();
  await early.close();

  // Open the link from the e-mail in another tab, as if on another device.
  const message = await mail.waitFor(email, 'Потвърди');
  const link = message.text.match(/https?:\/\/\S+verify-email\?token=\S+/)?.[0];
  expect(link).toBeTruthy();
  const linkTab = await context.newPage();
  await linkTab.goto(link!);
  await expect(linkTab.getByRole('heading', { name: 'Моите сгради' })).toBeVisible();
  await linkTab.close();

  // The first tab notices by itself and signs in without any extra step.
  await expect(page.getByRole('heading', { name: 'Моите сгради' })).toBeVisible({ timeout: 15_000 });

  // The session survives a reload, and sign-out ends it.
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Моите сгради' })).toBeVisible();
  await page.getByRole('button', { name: 'Профил' }).click();
  await page.getByRole('button', { name: 'Изход' }).click();
  await expect(page.getByRole('heading', { name: 'Вход' })).toBeVisible();

  await page.getByLabel('Имейл').fill(email);
  await page.getByLabel('Парола', { exact: true }).fill(PASSWORD);
  await page.getByRole('button', { name: 'Влез' }).click();
  await expect(page.getByRole('heading', { name: 'Моите сгради' })).toBeVisible();
});

test('forgotten password: code by e-mail, new password, sign in', async ({ page }) => {
  // Arrange: a confirmed account, created through the same public screens.
  const email = uniqueEmail('petar');
  await page.goto('/register');
  await fillRegistration(page, email);
  await page.getByRole('checkbox').check();
  await page.getByRole('button', { name: 'Създай профил' }).click();
  const confirmation = await mail.waitFor(email, 'Потвърди');
  await page.goto(confirmation.text.match(/https?:\/\/\S+verify-email\?token=\S+/)![0]);
  await page.getByRole('button', { name: 'Профил' }).click();
  await page.getByRole('button', { name: 'Изход' }).click();

  await page.getByRole('link', { name: 'Забравена парола?' }).click();
  await expect(page.getByRole('heading', { name: 'Забравена парола' })).toBeVisible();
  await document_fonts_ready(page);
  await shot(page, 'forgot-password');

  await page.getByLabel('Имейл').fill(email);
  await page.getByRole('button', { name: 'Изпрати код' }).click();
  await expect(page.getByRole('heading', { name: 'Нова парола' })).toBeVisible();

  // A wrong code is rejected next to the field.
  await page.getByLabel('Код от имейла').fill('000000');
  await page.getByLabel('Нова парола', { exact: true }).fill('a-brand-new-password');
  await page.getByLabel('Повтори паролата').fill('a-brand-new-password');
  const code = (await mail.waitFor(email, 'Код')).text.match(/\d{6}/)![0];
  if (code !== '000000') {
    await page.getByRole('button', { name: 'Запази паролата' }).click();
    await expect(page.getByText('Грешен или изтекъл код')).toBeVisible();
  }
  await shot(page, 'reset-password');

  await page.getByLabel('Код от имейла').fill(code);
  await page.getByRole('button', { name: 'Запази паролата' }).click();
  await expect(page.getByText('Паролата е сменена')).toBeVisible();

  await page.getByLabel('Имейл').fill(email);
  await page.getByLabel('Парола', { exact: true }).fill('a-brand-new-password');
  await page.getByRole('button', { name: 'Влез' }).click();
  await expect(page.getByRole('heading', { name: 'Моите сгради' })).toBeVisible();
});

test('signed-out visitors cannot open the signed-in area', async ({ page }) => {
  await page.goto('/home');
  await expect(page).toHaveURL(/\/login$/);
});

test('public legal pages open without an account', async ({ page }) => {
  await page.goto('/privacy');
  await expect(page.getByRole('heading', { name: 'Политика за поверителност' })).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await page.goto('/delete-account');
  await expect(page.getByRole('heading', { name: 'Изтриване на профил' })).toBeVisible();
});

/** Screenshots are only comparable once Sofia Sans has actually loaded. */
async function document_fonts_ready(page: Page): Promise<void> {
  await page.evaluate(() => document.fonts.ready);
}
