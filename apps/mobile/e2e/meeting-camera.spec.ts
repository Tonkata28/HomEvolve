import { expect, Page, test } from '@playwright/test';

const id = '00000000-0000-4000-8000-000000000128';
const base = {
  meetingId: id,
  buildingId: '',
  startsAt: '2026-12-08T16:00:00Z',
  opensAt: '2026-12-08T15:00:00Z',
  serverNow: '2026-12-08T15:00:00Z',
  startedAt: null,
  endedAt: null,
  state: 'WAITING',
  configured: true,
  canHost: false,
  canJoin: true,
  agenda: ['Ремонт на покрива', 'Бюджет за следващата година'],
};
async function login(page: Page) {
  await page.goto('/login');
  await page.getByLabel('Имейл').fill('sobstvenik@example.com');
  await page.getByLabel('Парола', { exact: true }).fill('HomEvolve-Demo-2026');
  await page.getByRole('button', { name: 'Влез', exact: true }).click();
  await page.getByRole('link', { name: /^Сграда „Липите“/ }).click();
  const buildingId = new URL(page.url()).pathname.split('/')[2];
  if (!buildingId) throw new Error('Missing building');
  return buildingId;
}

// Chromium's fake camera stands in for a real one.
test.use({
  launchOptions: {
    args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'],
  },
  permissions: ['camera', 'microphone'],
});

test('the camera preview is not reopened by the room status checks', async ({ page }) => {
  const buildingId = await login(page);
  // Count camera openings and stopped video tracks in the page.
  await page.addInitScript(() => {
    const w = window as unknown as { cameraOpens: number; videoStops: number };
    w.cameraOpens = 0;
    w.videoStops = 0;
    const media = navigator.mediaDevices;
    const getUserMedia = media.getUserMedia.bind(media);
    media.getUserMedia = (constraints) => {
      if (constraints?.video) w.cameraOpens++;
      return getUserMedia(constraints);
    };
    const stop = MediaStreamTrack.prototype.stop;
    MediaStreamTrack.prototype.stop = function (this: MediaStreamTrack) {
      if (this.kind === 'video' && this.readyState === 'live') w.videoStops++;
      return stop.call(this);
    };
  });
  // The real API answers every status check with a new serverNow, so each check re-renders the screen.
  let checks = 0;
  await page.route(`**/api/meetings/${id}/room`, (route) => {
    checks++;
    return route.fulfill({ json: { ...base, buildingId, serverNow: new Date().toISOString() } });
  });
  await page.goto(`/buildings/${buildingId}/community/meetings/${id}/room`);
  await page.locator('.lk-prejoin .lk-button-group.video > button').first().click();
  await expect(page.locator('.lk-prejoin video')).toBeVisible();
  await expect
    .poll(() => page.evaluate(() => (window as unknown as { cameraOpens: number }).cameraOpens))
    .toBeGreaterThan(0);
  // The preview opens the camera more than once while it starts (device list, preview track);
  // count from the first status check after that, not from the click.
  const checksAtStart = checks;
  await expect.poll(() => checks, { timeout: 10_000 }).toBeGreaterThan(checksAtStart);
  const before = await page.evaluate(() => {
    const w = window as unknown as { cameraOpens: number; videoStops: number };
    return { opens: w.cameraOpens, stops: w.videoStops };
  });
  const checksBefore = checks;
  await expect.poll(() => checks - checksBefore, { timeout: 15_000 }).toBeGreaterThanOrEqual(3);
  const after = await page.evaluate(() => {
    const w = window as unknown as { cameraOpens: number; videoStops: number };
    return { opens: w.cameraOpens, stops: w.videoStops };
  });
  expect(after).toEqual(before);
  await expect(page.locator('.lk-prejoin .lk-camera-off-note')).toHaveCount(0);
});
