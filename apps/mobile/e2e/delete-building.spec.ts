import { expect, test } from '@playwright/test';
import {
  addNeighbour,
  expectNoHorizontalOverflow,
  newBuilding,
  shot,
  signInWith,
} from './finance-helpers';
import { MailCatcher } from './mail-catcher';

/** The manager deletes (closes) a building. Uses a fresh building, never the demo data. */

const API = 'http://localhost:3000/api';
const mail = new MailCatcher();

test.beforeAll(() => mail.start());
test.afterAll(() => mail.stop());

test('the manager deletes the building and the neighbour loses it', async ({ page, request }) => {
  const fresh = await newBuilding(request, mail, 'delete');
  const neighbour = await addNeighbour(request, mail, fresh, 'Георги Петров', '2');

  await signInWith(page, fresh.refreshToken);
  await page.goto(`/buildings/${fresh.buildingId}/manage`);
  await page.getByRole('link', { name: /Изтрий сградата/ }).click();
  await expect(page.getByRole('heading', { name: 'Изтрий сградата' })).toBeVisible();
  const submit = page.getByRole('button', { name: 'Изтрий сградата завинаги' });
  await expect(submit).toBeDisabled();
  await expectNoHorizontalOverflow(page);
  await shot(page, 'delete-building');

  // The name must be typed, and the password must be right.
  await page.getByLabel(/Напиши името на сградата/).fill('Блок „Финанси“');
  await page.getByLabel('Потвърди с паролата си').fill('wrong-password');
  await submit.click();
  await expect(page.getByText('Паролата е неправилна.')).toBeVisible();
  await page.getByLabel('Потвърди с паролата си').fill('finance-test-password');
  await submit.click();
  await expect(page.getByRole('heading', { name: 'Моите сгради' })).toBeVisible();
  await expect(page.getByRole('link', { name: /Блок „Финанси“/ })).toHaveCount(0);

  // The neighbour no longer has it, and the bell says why.
  const headers = { Authorization: `Bearer ${neighbour.accessToken}` };
  const mine = await (await request.get(`${API}/my-buildings`, { headers })).json();
  expect(mine.buildings).toEqual([]);
  const bell = await (await request.get(`${API}/notifications`, { headers })).json();
  expect(bell.items.map((n: { kind: string }) => n.kind)).toContain('BUILDING_DELETED');
});
