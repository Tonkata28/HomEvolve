import { APIRequestContext, expect, Page, test } from '@playwright/test';
import { MailCatcher } from './mail-catcher';

/** Shared by the finance and cash tests: a fresh building per run, so runs never disturb each other. */

export const API = 'http://localhost:3000/api';
const PASSWORD = 'finance-test-password';

export async function shot(page: Page, name: string): Promise<void> {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: test.info().outputPath(`${name}.png`), fullPage: true });
}

export async function expectNoHorizontalOverflow(page: Page): Promise<void> {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
}

/** Opens a place of the building: from „Още“ on a phone, from the menu on the left on a computer. */
export async function openFromMenu(page: Page, name: string): Promise<void> {
  if (page.viewportSize()!.width >= 1024) {
    await page
      .getByRole('navigation', { name: 'Меню' })
      .getByRole('link', { name, exact: true })
      .click();
    return;
  }
  await page.getByRole('button', { name: 'Отвори менюто „Още“' }).click();
  await page.getByRole('button', { name, exact: true }).click();
}

export interface FreshBuilding {
  buildingId: string;
  condominiumId: string;
  joinCode: string;
  accessToken: string;
  refreshToken: string;
}

/** A new manager who owns apartment 1 in a new building of four apartments. */
export async function newBuilding(
  request: APIRequestContext,
  mail: MailCatcher,
  prefix: string,
): Promise<FreshBuilding> {
  const email = `${prefix}-${test.info().project.name}-${Date.now()}@example.com`;
  await request.post(`${API}/auth/register`, {
    data: { fullName: 'Мария Касиерова', email, password: PASSWORD, acceptedTerms: true },
  });
  const message = await mail.waitFor(email, 'Потвърди');
  const token = decodeURIComponent(message.text.match(/token=([\w%-]+)/)?.[1] ?? '');
  const session = await (
    await request.post(`${API}/auth/verify-email`, { data: { token } })
  ).json();
  const created = await request.post(`${API}/buildings`, {
    headers: { Authorization: `Bearer ${session.accessToken}` },
    data: {
      name: 'Блок „Финанси“',
      city: 'София',
      address: 'ул. Касата 4',
      managementMode: 'TOGETHER',
      entrances: [
        {
          name: 'А',
          floors: 2,
          units: ['1', '2', '3', '4'].map((number, i) => ({
            number,
            floor: Math.floor(i / 2) + 1,
          })),
        },
      ],
      myUnit: { entrance: 'А', number: '1' },
      bankAccount: { holder: 'ЕС ул. Касата 4', iban: 'BG80BNBG96611020345678', bankName: 'ОББ' },
    },
  });
  expect(created.status()).toBe(201);
  const body = await created.json();
  // A sign-in of its own for the browser: the refresh token above was already used once.
  const login = await (
    await request.post(`${API}/auth/login`, { data: { email, password: PASSWORD } })
  ).json();
  return {
    buildingId: body.buildingId,
    condominiumId: body.entrances[0].condominiumId,
    joinCode: body.entrances[0].joinCode,
    accessToken: login.accessToken,
    refreshToken: login.refreshToken,
  };
}

/** Lets the browser start signed in as that person. */
export async function signInWith(page: Page, refreshToken: string): Promise<void> {
  await page.addInitScript((token: string) => {
    if (!localStorage.getItem('homevolve.refreshToken')) {
      localStorage.setItem('homevolve.refreshToken', token);
    }
  }, refreshToken);
}

/** A new neighbour who owns `unit` in the fresh building, approved by its manager. Returns a refresh token. */
export async function addNeighbour(
  request: APIRequestContext,
  mail: MailCatcher,
  fresh: FreshBuilding,
  fullName: string,
  unit: string,
): Promise<{ refreshToken: string; accessToken: string }> {
  const email = `n${unit}-${test.info().project.name}-${Date.now()}@example.com`;
  await request.post(`${API}/auth/register`, {
    data: { fullName, email, password: PASSWORD, acceptedTerms: true },
  });
  const message = await mail.waitFor(email, 'Потвърди');
  const token = decodeURIComponent(message.text.match(/token=([\w%-]+)/)?.[1] ?? '');
  const session = await (
    await request.post(`${API}/auth/verify-email`, { data: { token } })
  ).json();
  const headers = { Authorization: `Bearer ${session.accessToken}` };
  const found = await (
    await request.post(`${API}/join/lookup`, { headers, data: { code: fresh.joinCode } })
  ).json();
  const unitId = found.entrances[0].units.find((u: { number: string }) => u.number === unit).id;
  await request.post(`${API}/join-requests`, {
    headers,
    data: { code: fresh.joinCode, role: 'OWNER', unitIds: [unitId] },
  });
  const manager = { Authorization: `Bearer ${fresh.accessToken}` };
  const incoming = await (
    await request.get(`${API}/join-requests/incoming`, { headers: manager })
  ).json();
  const mine = incoming.find((r: { email: string }) => r.email === email);
  expect(
    (await request.post(`${API}/join-requests/${mine.id}/approve`, { headers: manager })).status(),
  ).toBe(204);
  const login = await (
    await request.post(`${API}/auth/login`, { data: { email, password: PASSWORD } })
  ).json();
  return { refreshToken: login.refreshToken, accessToken: login.accessToken };
}
