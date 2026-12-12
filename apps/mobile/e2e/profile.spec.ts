import { expect, test } from '@playwright/test';
import { MailCatcher } from './mail-catcher';

const mail = new MailCatcher();
const apiUrl = process.env.PROFILE_API_URL ?? 'http://localhost:3000';
const password = 'profile-test-password';
test.beforeAll(() => mail.start());
test.afterAll(() => mail.stop());

test('profile changes need the password, name and e-mail also a code', async ({
  page,
  request,
}) => {
  const email = `profile-${test.info().project.name}-${Date.now()}@example.com`;
  const register = await request.post(`${apiUrl}/api/auth/register`, {
    data: { fullName: 'Мария Иванова', email, password, acceptedTerms: true },
  });
  expect(register.status()).toBe(201);
  const verification = await mail.waitFor(email, 'Потвърди');
  const token = new URL(verification.text.match(/https?:\/\/\S+/)![0]).searchParams.get('token');
  const session = await request.post(`${apiUrl}/api/auth/verify-email`, {
    data: { token },
  });
  expect(session.ok()).toBeTruthy();
  const body = await session.json();
  await page.addInitScript((refreshToken: string) => {
    if (!localStorage.getItem('homevolve.refreshToken'))
      localStorage.setItem('homevolve.refreshToken', refreshToken);
  }, body.refreshToken);
  await page.goto('/profile');
  await expect(page.getByRole('heading', { name: 'Лични данни' })).toBeVisible();
  await page.getByRole('button', { name: /Език/ }).click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.getByRole('button', { name: 'Разбрах' }).click();
  await expect(page.getByRole('dialog')).not.toBeVisible();
  await page.getByRole('link', { name: /^Име / }).click();
  await page.getByLabel('Име и фамилия').fill('Мария Петрова');
  await page.getByLabel('Текуща парола').fill('wrong');
  await page.getByRole('button', { name: 'Изпрати код' }).click();
  await expect(page.getByRole('alert')).toContainText('неправилна');
  await page.getByLabel('Текуща парола').fill(password);
  await page.getByRole('button', { name: 'Изпрати код' }).click();
  await expect(page.getByRole('heading', { name: 'Въведи кода' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Потвърди' })).toBeDisabled();
  const code = (await mail.waitFor(email, 'Код за промяна')).text.match(/\d{6}/)![0];
  await page.getByLabel('Шестцифрен код').fill(code);
  await page.getByRole('button', { name: 'Потвърди' }).click();
  await expect(page.getByRole('heading', { name: 'Промяната е запазена' })).toBeVisible();
  await page.getByRole('button', { name: 'Към профила' }).click();
  await expect(page.getByRole('heading', { name: 'Мария Петрова', exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Мария Петрова', exact: true })).toBeVisible();
  // The phone is a plain contact: the password is enough, no code.
  await page.getByRole('link', { name: /^Телефон / }).click();
  await page.getByLabel('Телефонен номер').fill('0888 123 456');
  await page.getByLabel('Текуща парола').fill(password);
  await page.getByRole('button', { name: 'Запази' }).click();
  await expect(page.getByRole('alert')).toContainText('международен код');
  await page.getByLabel('Телефонен номер').fill('+359 888 123 456');
  await page.getByRole('button', { name: 'Запази' }).click();
  await expect(page.getByRole('link', { name: /^Телефон \+359888123456/ })).toBeVisible();
  await page.screenshot({ path: test.info().outputPath('profile.png'), fullPage: true });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
  ).toBeTruthy();
});

test('an account is deleted from the profile with the password', async ({ page, request }) => {
  const email = `delete-${test.info().project.name}-${Date.now()}@example.com`;
  await request.post(`${apiUrl}/api/auth/register`, {
    data: { fullName: 'Петя Тодорова', email, password, acceptedTerms: true },
  });
  const verification = await mail.waitFor(email, 'Потвърди');
  const token = new URL(verification.text.match(/https?:\/\/\S+/)![0]).searchParams.get('token');
  const body = await (
    await request.post(`${apiUrl}/api/auth/verify-email`, { data: { token } })
  ).json();
  await page.addInitScript((refreshToken: string) => {
    if (!localStorage.getItem('homevolve.refreshToken'))
      localStorage.setItem('homevolve.refreshToken', refreshToken);
  }, body.refreshToken);

  await page.goto('/profile');
  await page.getByRole('link', { name: 'Изтрий профила' }).click();
  await expect(page.getByRole('heading', { name: 'Изтрий профила' })).toBeVisible();
  await expect(page.getByText('собствеността на апартамента в домовата книга;')).toBeVisible();
  // Not a manager: no warning about an entrance left without one.
  await expect(page.getByRole('note')).toHaveCount(0);
  await page.screenshot({ path: test.info().outputPath('delete-account.png'), fullPage: true });

  await page.getByLabel('Потвърди с паролата си').fill('wrong-password');
  await page.getByRole('button', { name: 'Изтрий профила завинаги' }).click();
  await expect(page.getByRole('alert')).toContainText('неправилна');

  await page.getByLabel('Потвърди с паролата си').fill(password);
  await page.getByRole('button', { name: 'Изтрий профила завинаги' }).click();
  await expect(page.getByText('Профилът е изтрит.')).toBeVisible();
  const login = await request.post(`${apiUrl}/api/auth/login`, { data: { email, password } });
  expect(login.status()).toBe(401);
});

test('the dark theme is off by default, switches in the profile and stays after a reload', async ({
  page,
  request,
}) => {
  const email = `theme-${test.info().project.name}-${Date.now()}@example.com`;
  const register = await request.post(`${apiUrl}/api/auth/register`, {
    data: { fullName: 'Тъмна Тема', email, password, acceptedTerms: true },
  });
  expect(register.status()).toBe(201);
  const verification = await mail.waitFor(email, 'Потвърди');
  const token = new URL(verification.text.match(/https?:\/\/\S+/)![0]).searchParams.get('token');
  const session = await request.post(`${apiUrl}/api/auth/verify-email`, { data: { token } });
  expect(session.ok()).toBeTruthy();
  const body = await session.json();
  await page.addInitScript((refreshToken: string) => {
    if (!localStorage.getItem('homevolve.refreshToken'))
      localStorage.setItem('homevolve.refreshToken', refreshToken);
  }, body.refreshToken);
  await page.goto('/profile');
  const html = page.locator('html');
  const toggle = page.getByRole('switch', { name: 'Тъмна тема' });
  await expect(toggle).toHaveAttribute('aria-checked', 'false');
  await expect(html).not.toHaveAttribute('data-theme', 'dark');
  await toggle.click();
  await expect(toggle).toHaveAttribute('aria-checked', 'true');
  await expect(html).toHaveAttribute('data-theme', 'dark');
  await expect(page.locator('body')).toHaveCSS('background-color', 'rgb(15, 26, 36)');
  await page.reload();
  await expect(html).toHaveAttribute('data-theme', 'dark');
  await expect(page.getByRole('switch', { name: 'Тъмна тема' })).toHaveAttribute(
    'aria-checked',
    'true',
  );
  await page.getByRole('switch', { name: 'Тъмна тема' }).click();
  await expect(html).toHaveAttribute('data-theme', 'light');
  await expect(page.locator('body')).toHaveCSS('background-color', 'rgb(240, 245, 250)');
});
