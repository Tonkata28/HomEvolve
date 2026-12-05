/*
 * HomEvolve push messages in the browser (src/lib/push.ts, apps/api/app/push/sender.py).
 *
 * The server sends {id, title, body, url}. Show a device notification even while HomEvolve is
 * in front; the in-app bell still updates independently. Tapping opens /notifications/open, which marks
 * the notification read and goes to the place it is about. This worker handles nothing else
 * (no caching, no requests).
 */
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (event) => event.waitUntil(self.clients.claim()));

self.addEventListener('push', (event) => {
  let data = {};
  try {
    const payload = event.data ? event.data.json() : {};
    data = payload && typeof payload === 'object' && !Array.isArray(payload) ? payload : {};
  } catch {
    data = { title: 'HomEvolve', body: event.data ? event.data.text() : '' };
  }
  event.waitUntil(
    (async () => {
      await self.registration.showNotification(data.title || 'HomEvolve', {
        body: data.body || '',
        icon: '/favicon.png',
        tag: data.id,
        lang: 'bg',
        data: { id: data.id, url: data.url || '/notifications' },
      });
    })(),
  );
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const { id, url } = event.notification.data || {};
  const path = id
    ? `/notifications/open?id=${encodeURIComponent(id)}&to=${encodeURIComponent(url || '/notifications')}`
    : '/notifications';
  event.waitUntil(
    (async () => {
      const windows = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
      const open = windows.find((w) => new URL(w.url).origin === self.location.origin);
      if (open) {
        await open.focus();
        open.postMessage({ type: 'push-open', path });
        return;
      }
      await self.clients.openWindow(path);
    })(),
  );
});
