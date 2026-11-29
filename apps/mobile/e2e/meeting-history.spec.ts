import { expect, test } from '@playwright/test';
import {
  API,
  addNeighbour,
  expectNoHorizontalOverflow,
  newBuilding,
  signInWith,
} from './finance-helpers';
import { MailCatcher } from './mail-catcher';

const mail = new MailCatcher();
test.beforeAll(() => mail.start());
test.afterAll(() => mail.stop());

test('completed minutes leave upcoming, appear in history and include the final edits for residents', async ({
  page,
  browser,
  request,
}) => {
  test.setTimeout(60_000);
  const fresh = await newBuilding(request, mail, 'meeting-history');
  const resident = await addNeighbour(request, mail, fresh, 'Георги Петров', '2');
  const headers = { Authorization: `Bearer ${fresh.accessToken}` };
  const create = async (place: string, delay: number) => {
    const result = await request.post(`${API}/buildings/${fresh.buildingId}/meetings`, {
      headers,
      data: {
        kind: 'GENERAL',
        startsAt: new Date(Date.now() + delay).toISOString(),
        place,
        format: 'IN_PERSON',
        agenda: ['Бюджет за общите части'],
      },
    });
    expect(result.status()).toBe(201);
    return result.json();
  };
  const later = await create('Остава предстоящо', 86_400_000);
  const first = await create('За приключване', 5_000);
  await signInWith(page, fresh.refreshToken);
  const community = `/buildings/${fresh.buildingId}/community?tab=meetings`;
  await page.goto(community);
  await expect(
    page.getByRole('heading', { name: 'Предстоящи събрания', exact: true }),
  ).toBeVisible();
  await expect(page.locator('article')).toHaveCount(2);
  await page.goto(`/buildings/${fresh.buildingId}/community/meetings/${first.id}/protocol`);
  await page.getByLabel('Кой председателства?').fill('Мария Касиерова');
  await page.getByLabel('Кой води протокола?').fill('Георги Петров');
  await page.getByRole('button', { name: 'Запази чернова', exact: true }).click();
  await expect(page.getByText('Черновата е запазена (версия 1).')).toBeVisible();
  await page.getByLabel('Други бележки (по желание)').fill('Последна редакция преди публикуване.');
  const publish = page.getByRole('button', { name: 'Публикувай протокола', exact: true });
  await expect(publish).toBeEnabled({ timeout: 16_000 });
  await publish.click();
  await page
    .getByRole('alertdialog')
    .getByRole('button', { name: 'Публикувай протокола', exact: true })
    .click();
  await expect(page.getByText('Протоколът е публикуван.', { exact: true })).toBeVisible();
  await page.goto(community);
  await expect(page.locator('article')).toHaveCount(1);
  await expect(page.locator('article')).toContainText('Остава предстоящо');
  await expect(page.locator('article')).not.toContainText('За приключване');
  await expect(page.getByRole('button', { name: 'Подробности за „Общо събрание“' })).toHaveCount(1);
  await page.getByRole('button', { name: 'Подробности за „Общо събрание“' }).click();
  await expect(page.getByRole('button', { name: 'Преглед на протокола' })).toBeVisible();
  await expectNoHorizontalOverflow(page);
  const context = await browser.newContext({ viewport: page.viewportSize() ?? undefined });
  try {
    const owner = await context.newPage();
    await signInWith(owner, resident.refreshToken);
    await owner.goto(community);
    await expect(owner.locator('article')).toHaveCount(1);
    await expect(owner.locator('article')).toContainText('Остава предстоящо');
    await owner.getByRole('button', { name: 'Подробности за „Общо събрание“' }).click();
    await expect(owner.getByRole('button', { name: 'Преглед на протокола' })).toBeVisible();
    await expect(owner.getByRole('link', { name: 'Протоколен асистент' })).toHaveCount(0);
    await expectNoHorizontalOverflow(owner);
    const published = await request.get(`${API}/meetings/${first.id}/protocol`, {
      headers: { Authorization: `Bearer ${resident.accessToken}` },
    });
    expect(published.status()).toBe(200);
    expect((await published.json()).answers.notes).toBe('Последна редакция преди публикуване.');
    const rows = await (
      await request.get(`${API}/buildings/${fresh.buildingId}/meetings`, { headers })
    ).json();
    expect(
      rows.filter((m: { upcoming: boolean }) => m.upcoming).map((m: { id: string }) => m.id),
    ).toEqual([later.id]);
  } finally {
    await context.close();
  }
});
