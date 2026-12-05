import { expect, Page, test } from '@playwright/test';

/** "Документи" (Figma 719:5723) and "Оферти" (719:5763). Uses the demo data of „Изгрев“. */

const DEMO_PASSWORD = 'HomEvolve-Demo-2026';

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

async function openDocuments(page: Page, email: string): Promise<void> {
  await page.goto('/login');
  await page.getByLabel('Имейл').fill(email);
  await page.getByLabel('Парола', { exact: true }).fill(DEMO_PASSWORD);
  await page.getByRole('button', { name: 'Влез' }).click();
  await page.getByRole('link', { name: /^Блок „Изгрев“/ }).click();
  await page.getByRole('button', { name: 'Отвори менюто „Още“' }).click();
  await page.getByRole('button', { name: 'Документи' }).click();
  await expect(page.getByRole('heading', { name: 'Документи' })).toBeVisible();
}

test('a resident finds the rules, the protocol and the offers', async ({ page }) => {
  await openDocuments(page, 'sobstvenik@example.com');
  await expect(page.getByRole('button', { name: /Правила и договори/ })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Последно добавени' })).toBeVisible();
  // Residents do not upload.
  await expect(page.getByRole('button', { name: 'Качи документ' })).toHaveCount(0);
  await expectNoHorizontalOverflow(page);
  await shot(page, 'documents-hub');

  await page.getByLabel('Търси документ').fill('правилник');
  await expect(
    page.getByRole('button', { name: /Отвори Правилник за вътрешния ред/ }),
  ).toBeVisible();
  await page.getByLabel('Търси документ').fill('');

  await page.getByRole('button', { name: /Протоколи и покани/ }).click();
  await expect(
    page.getByRole('button', { name: /Отвори Протокол · Общо събрание/ }).first(),
  ).toBeVisible();
  await page.getByRole('button', { name: 'Назад' }).click();

  await page.getByRole('button', { name: /^Оферти/ }).click();
  await expect(page.getByRole('heading', { name: 'Ремонт на покрива' })).toBeVisible();
  await expect(page.getByText(/Най-ниска цена/).first()).toBeVisible();
  await expect(page.getByText(/Избрана · договор от 10 октомври/)).toBeVisible();
  await expect(page.getByRole('button', { name: '+ Качи оферта' })).toHaveCount(0);
  await expectNoHorizontalOverflow(page);
  await shot(page, 'documents-offers');

  await page.getByRole('button', { name: /Строй Инвест ЕООД/ }).click();
  const sheet = page.getByRole('dialog', { name: 'Строй Инвест ЕООД' });
  await expect(sheet.getByRole('button', { name: 'Отвори офертата' })).toBeVisible();
  await expect(sheet.getByRole('button', { name: 'Отбележи като избрана' })).toHaveCount(0);
});

test('the manager uploads a document and adds an offer', async ({ page }) => {
  const stamp = `${test.info().project.name}-${Date.now()}`;
  await openDocuments(page, 'upravitel@example.com');

  // Into a shelf that also lists what Meetings makes: an old protocol scanned on paper.
  await page.getByRole('button', { name: 'Качи документ' }).click();
  const sheet = page.getByRole('dialog', { name: 'Нов документ' });
  await expect(sheet.getByRole('radio')).toHaveText([
    'Протоколи и покани',
    'Финансови отчети и фактури',
    'Правила и договори',
    'Технически документи',
  ]);
  await sheet.getByRole('radio', { name: 'Протоколи и покани' }).click();
  await sheet.getByLabel('Име на документа').fill(`Протокол от 2019 ${stamp}`);
  await sheet.locator('input[type=file]').setInputFiles({
    name: 'protokol.pdf',
    mimeType: 'application/pdf',
    buffer: Buffer.from('%PDF-1.4 old protocol'),
  });
  await sheet.getByRole('button', { name: 'Качи' }).click();
  await expect(sheet).toBeHidden();
  const uploaded = new RegExp(`Отвори Протокол от 2019 ${stamp}`);

  await page.getByRole('button', { name: /Протоколи и покани/ }).click();
  await expect(page.getByRole('button', { name: uploaded })).toBeVisible();
  // The protocol made in the app is listed too, but cannot be removed from here.
  await expect(
    page.getByRole('button', { name: /Премахни: Протокол · Общо събрание/ }),
  ).toHaveCount(0);
  await expect(page.getByText(/не се трият оттук/)).toBeVisible();
  await shot(page, 'documents-protocols-manager');
  await page.getByRole('button', { name: 'Назад' }).click();

  // Removed from "Последно добавени" on the hub.
  await page
    .getByRole('button', { name: new RegExp(`Премахни: Протокол от 2019 ${stamp}`) })
    .click();
  await page.getByRole('alertdialog').getByRole('button', { name: 'Премахни' }).click();
  await expect(page.getByRole('button', { name: uploaded })).toHaveCount(0);

  await page.getByRole('button', { name: /^Оферти/ }).click();
  await page.getByRole('button', { name: '+ Качи оферта' }).click();
  const offer = page.getByRole('dialog', { name: 'Нова оферта' });
  await offer.getByRole('radio', { name: 'Нов ремонт' }).click();
  await offer.getByLabel('Ремонт', { exact: true }).fill(`Боядисване ${stamp}`);
  await offer.getByLabel('Фирма').fill('Бояджийска фирма ООД');
  await offer.getByLabel('Сума (€)').fill('1200,50');
  await offer.getByRole('button', { name: 'Запази офертата' }).click();
  await expect(offer).toBeHidden();
  await expect(page.getByRole('heading', { name: `Боядисване ${stamp}` })).toBeVisible();

  const job = page
    .locator('section')
    .filter({ has: page.getByRole('heading', { name: `Боядисване ${stamp}` }) });
  await job.getByRole('button', { name: /Бояджийска фирма ООД/ }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Отбележи като избрана' }).click();
  await expect(job.getByText('Избрана')).toBeVisible();
  await expect(job.getByText(/1\s?200,50\s€/)).toBeVisible();

  await job.getByRole('button', { name: /Бояджийска фирма ООД/ }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Премахни офертата' }).click();
  await page.getByRole('alertdialog').getByRole('button', { name: 'Премахни' }).click();
  // It was the only offer, so the repair job is gone as well.
  await expect(page.getByRole('heading', { name: `Боядисване ${stamp}` })).toHaveCount(0);
});
