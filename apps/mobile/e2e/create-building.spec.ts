import { APIRequestContext, Browser, BrowserContext, expect, Page, test } from '@playwright/test';
import { MailCatcher } from './mail-catcher';

/** Creating a building (Figma row 3) and handing an entrance to a second manager. */

const API = 'http://localhost:3000/api';
const PASSWORD = 'correct-horse-battery';
const mail = new MailCatcher();

test.beforeAll(() => mail.start());
test.afterAll(() => mail.stop());

async function shot(page: Page, name: string): Promise<void> {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: test.info().outputPath(`${name}.png`), fullPage: true });
}

async function expectNoHorizontalOverflow(page: Page): Promise<void> {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
}

async function newConfirmedAccount(request: APIRequestContext, label: string, fullName: string): Promise<string> {
  const email = `${label}-${test.info().project.name}-${Date.now()}@example.com`;
  expect(
    (await request.post(`${API}/auth/register`, { data: { fullName, email, password: PASSWORD, acceptedTerms: true } })).status(),
  ).toBe(201);
  const message = await mail.waitFor(email, 'Потвърди');
  const token = decodeURIComponent(message.text.match(/token=([\w%-]+)/)?.[1] ?? '');
  expect((await request.post(`${API}/auth/verify-email`, { data: { token } })).status()).toBe(200);
  return email;
}

async function signIn(page: Page, email: string): Promise<void> {
  await page.getByLabel('Имейл').fill(email);
  await page.getByLabel('Парола', { exact: true }).fill(PASSWORD);
  await page.getByRole('button', { name: 'Влез' }).click();
}

/** A house book as a real PDF with a text layer, printed by the browser itself. */
async function houseBookPdf(browser: Browser): Promise<string> {
  const path = test.info().outputPath('domova-kniga.pdf');
  const page = await browser.newPage();
  await page.setContent(`
    <h1>Домова книга на етажната собственост</h1>
    <h2>Вход А</h2>
    <p>Ап. 1, ет. 1 — Здравко Айвазов, 4,120%</p>
    <p>Ап. 2, ет. 1 — Калоян Киков, Мария Кикова</p>
    <p>Ап. 3 ет. 2 Иванов</p>
    <table><tr><td>Ап. 4</td><td>ет. 2</td><td>Ангел Ангелов</td><td>3,905%</td></tr></table>
    <h2>Вход Б</h2>
    <p>Ап. 1, ет. 1 — Ангел Панайотов</p>
    <p>Ап. 25, ет. 9 — Петър Петров</p>`);
  await page.pdf({ path, format: 'A4' });
  await page.close();
  return path;
}

/** The share sheet cannot be driven in a test, so sharing falls back to the clipboard. */
async function useClipboardInsteadOfShare(context: BrowserContext): Promise<void> {
  await context.grantPermissions(['clipboard-read', 'clipboard-write']);
  await context.addInitScript(() => {
    Object.defineProperty(navigator, 'share', { value: undefined, configurable: true });
  });
}

test('a manager creates a building and invites a manager for the other entrance', async ({ page, request, browser }) => {
  await useClipboardInsteadOfShare(page.context());
  const creator = await newConfirmedAccount(request, 'creator', 'Иван Петров');
  await page.goto('/login');
  await signIn(page, creator);
  await page.getByRole('button', { name: 'Създай сграда' }).click();

  // Step 1: required fields are checked before moving on.
  await expect(page.getByRole('heading', { name: 'Данни за сградата' })).toBeVisible();
  await page.getByRole('button', { name: 'Продължи' }).click();
  await expect(page.getByText('Попълни полето').first()).toBeVisible();
  await page.getByLabel('Име на сградата').fill('Сграда „Тест“');
  await page.getByLabel('Град или село').fill('Пловдив');
  await page.getByLabel('Улица и номер').fill('ул. Тестова 7');
  await page.getByLabel('Пощенски код').fill('4000');
  await expectNoHorizontalOverflow(page);
  await shot(page, 'create-1-data');
  await page.getByRole('button', { name: 'Продължи' }).click();

  // Step 2: two entrances, managed separately.
  await expect(page.getByRole('heading', { name: 'Входове и етажи' })).toBeVisible();
  await page.getByRole('button', { name: 'Добави вход' }).click();
  for (const input of await page.getByLabel('Етажи').all()) await input.fill('3');
  for (const input of await page.getByLabel('Обекти').all()) await input.fill('6');
  await expect(page.getByText('Общо: 2 входа · 12 обекта')).toBeVisible();
  await page.getByText('Всеки вход поотделно').click();
  await expectNoHorizontalOverflow(page);
  await shot(page, 'create-2-entrances');
  await page.getByRole('button', { name: 'Продължи' }).click();

  // Step 2b: I manage Б, my apartment is in А.
  await expect(page.getByRole('heading', { name: 'Кои входове управляваш?' })).toBeVisible();
  await page.getByRole('button', { name: 'Продължи' }).click();
  await expect(page.getByText('Избери поне един вход')).toBeVisible();
  await page.getByRole('button', { name: 'Вход Б', exact: true }).click();
  await page.getByRole('button', { name: 'Във Вход А' }).click();
  await page.getByLabel('Номер на апартамента').selectOption({ label: 'Ап. 2 — етаж 1' });
  await expect(page.getByText('Ставаш собственик там, когато домоуправителят на Вход А одобри')).toBeVisible();
  await shot(page, 'create-2b-role');
  await page.getByRole('button', { name: 'Продължи' }).click();

  // Step 3: upload a house book PDF; it is read on the device and the owners are filled in.
  await expect(page.getByRole('heading', { name: 'Домова книга' })).toBeVisible();
  await page.getByRole('button', { name: 'Продължи' }).click();
  await expect(page.getByText('Качи файл или избери „попълни ръчно“')).toBeVisible();
  await page.getByLabel('Качи домовата книга').setInputFiles(await houseBookPdf(browser));
  await expect(page.getByText('разпознат')).toBeVisible({ timeout: 30_000 });
  await shot(page, 'create-3-upload');
  await page.getByRole('button', { name: 'Продължи' }).click();

  await expect(page.getByRole('heading', { name: 'Провери домовата книга' })).toBeVisible();
  await expect(page.getByLabel('Ап. 1 · ет. 1 — Собственик (по желание)').first()).toHaveValue('Здравко Айвазов');
  await expect(page.getByLabel('Ап. 2 · ет. 1 — Собственик (по желание)').first()).toHaveValue('Калоян Киков, Мария Кикова');
  await expect(page.getByLabel('Ап. 4 · ет. 2 — Собственик (по желание)').first()).toHaveValue('Ангел Ангелов');
  await expect(page.getByText('Ап. 25, вх. Б — Петър Петров')).toBeVisible(); // not an apartment of entrance Б
  await expect(page.getByRole('button', { name: 'За проверка 8' })).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await shot(page, 'create-3-review');
  // The unclear row (ап. 3) is completed by hand.
  await page.getByLabel('Ап. 3 · ет. 2 — Собственик (по желание)').first().fill('Георги Иванов');
  await expect(page.getByRole('button', { name: 'За проверка 7' })).toBeVisible();
  await page.getByRole('button', { name: 'Продължи' }).click();

  // Step 4: a personal account gets a warning; a mistyped IBAN is stopped.
  await expect(page.getByRole('heading', { name: 'Банкова сметка' })).toBeVisible();
  await page.getByLabel('Титуляр точно както е в банката').fill('Иван Петров Иванов');
  await expect(page.getByText('Сметката изглежда лична')).toBeVisible();
  await page.getByLabel('IBAN').fill('BG81 BNBG 9661 1020 3456 78');
  await page.getByLabel('Банка', { exact: true }).fill('ОББ');
  await shot(page, 'create-4-bank');
  await page.getByRole('button', { name: 'Продължи' }).click();
  await expect(page.getByText('Невалиден IBAN')).toBeVisible();
  await page.getByLabel('Титуляр точно както е в банката').fill('ЕС ул. Тестова 7, вх. Б');
  await expect(page.getByText('Сметката изглежда лична')).toHaveCount(0);
  await page.getByLabel('IBAN').fill('bg80bnbg96611020345678');
  await page.getByRole('button', { name: 'Продължи' }).click();

  // Step 5: review, then create.
  await expect(page.getByRole('heading', { name: 'Провери данните' })).toBeVisible();
  await expect(page.getByText('BG80 BNBG 9661 1020 3456 78')).toBeVisible();
  await expect(page.getByText('12 обекта · 6 собственика')).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await shot(page, 'create-5-review');
  await page.getByRole('button', { name: 'Създай сградата' }).click();

  // Done: my entrance is ready, the other waits for a manager.
  await expect(page.getByRole('heading', { name: 'Сградата е създадена' })).toBeVisible();
  await expect(page.getByText('Ти си домоуправител на Вход Б')).toBeVisible();
  await expect(page.getByText('Чака управител')).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await shot(page, 'create-6-done');

  await page.getByRole('button', { name: 'Покани управител' }).click();
  await expect(page.getByText('Връзката за управителя е копирана')).toBeVisible();
  const inviteLink = await page.evaluate(() => navigator.clipboard.readText());
  expect(inviteLink).toMatch(/\/invite\/[\w-]+$/);

  await page.getByRole('button', { name: 'Към сградата' }).click();
  await expect(page.getByText('Сграда „Тест“').first()).toBeVisible();
  await expect(page.getByText('Управител на Вход Б')).toBeVisible();
  await expect(page.getByText('Очаква одобрение')).toBeVisible(); // my apartment in entrance А

  // A second person opens the invite while signed out, signs in, comes back and accepts.
  const second = await newConfirmedAccount(request, 'second', 'Мария Георгиева');
  const other = await browser.newContext();
  const otherPage = await other.newPage();
  await otherPage.goto(new URL(inviteLink).pathname);
  await otherPage.getByRole('button', { name: 'Към входа' }).click();
  await signIn(otherPage, second);
  await expect(otherPage.getByRole('heading', { name: 'Покана за управител' })).toBeVisible();
  await expect(otherPage.getByText('Поканен си да управляваш Вход А.')).toBeVisible();
  await shot(otherPage, 'invite-accept');
  await otherPage.getByRole('button', { name: 'Приеми поканата' }).click();
  await expect(otherPage.getByText('Управител на Вход А')).toBeVisible();
  await other.close();
});

test('a photo of a house book is recognized on the device (OCR)', async ({ page, request, browser }) => {
  // OCR is slow; one width is enough to prove it works.
  test.skip(test.info().project.name !== 'desktop', 'checked once, on desktop');
  test.setTimeout(180_000);

  // A "photo": the house book rendered as a picture, as a phone camera would deliver it.
  const photoPage = await browser.newPage({ viewport: { width: 1000, height: 700 } });
  await photoPage.setContent(`
    <body style="background:#f4f1ea;font:28px/1.6 Arial,sans-serif;padding:40px;color:#222">
      <p>Ап. 1, ет. 1 — Здравко Айвазов</p>
      <p>Ап. 2, ет. 1 — Мария Кикова</p>
      <p>Ап. 3, ет. 2 — Ангел Панайотов</p>
    </body>`);
  const photo = test.info().outputPath('domova-kniga-snimka.png');
  await photoPage.screenshot({ path: photo });
  await photoPage.close();

  const email = await newConfirmedAccount(request, 'ocr', 'Иван Петров');
  await page.goto('/login');
  await signIn(page, email);
  await page.getByRole('button', { name: 'Създай сграда' }).click();
  await page.getByLabel('Име на сградата').fill('Сграда „Снимка“');
  await page.getByLabel('Град или село').fill('София');
  await page.getByLabel('Улица и номер').fill('ул. Тестова 9');
  await page.getByRole('button', { name: 'Продължи' }).click();
  await page.getByLabel('Етажи').fill('2');
  await page.getByLabel('Обекти').fill('4');
  await page.getByRole('button', { name: 'Продължи' }).click();
  await page.getByRole('button', { name: 'Продължи' }).click(); // no apartment of my own

  await page.getByLabel('Качи домовата книга').setInputFiles(photo);
  await expect(page.getByText('разпознат')).toBeVisible({ timeout: 150_000 });
  await page.getByRole('button', { name: 'Продължи' }).click();
  await expect(page.getByLabel('Ап. 1 · ет. 1 — Собственик (по желание)')).toHaveValue('Здравко Айвазов');
  await expect(page.getByLabel('Ап. 3 · ет. 2 — Собственик (по желание)')).toHaveValue('Ангел Панайотов');
  await shot(page, 'ocr-photo-review');
});
