import { Capacitor } from '@capacitor/core';
import { Preferences } from '@capacitor/preferences';
import { PushNotifications } from '@capacitor/push-notifications';
import { api, onBeforeSignOut } from './api-client';

/**
 * Push notifications on this device (apps/api/app/push): every new notification in „Известия“
 * also shows on the phone or in the browser while the app is closed.
 *
 * Browser: Web Push through a small service worker (public/push-sw.js) and the server's VAPID key.
 * Android: Firebase Cloud Messaging through @capacitor/push-notifications. That plugin needs the
 * Firebase file android/app/google-services.json; without it registering would crash the app, so
 * the build turns Android push on only with VITE_ANDROID_PUSH=true (docs/push.md).
 *
 * Which kinds come as push is an account setting on the server; this file only decides whether
 * THIS device receives them.
 */

export type PushState =
  /** This browser or build cannot receive push, or the server has no keys for it. */
  | 'unsupported'
  /** The person refused notifications in the browser or phone settings. */
  | 'blocked'
  | 'off'
  | 'on';

type PushConfig = { webPublicKey: string | null; android: boolean };

const isNative = Capacitor.isNativePlatform();
const androidPushBuilt = import.meta.env.VITE_ANDROID_PUSH === 'true';
const SW_URL = '/push-sw.js';
/** Android: the Firebase token the server knows, and whether the person switched push off. */
const TOKEN_KEY = 'homevolve.pushToken';
const OFF_KEY = 'homevolve.pushOff';
/** Android: the phone's permission question was shown once already; it is not repeated by itself. */
const ASKED_KEY = 'homevolve.pushAsked';
const CHANNEL = 'homevolve';

let configCache: Promise<PushConfig> | null = null;
function pushConfig(): Promise<PushConfig> {
  configCache ??= api<PushConfig>('GET', '/push/config').catch((error) => {
    configCache = null;
    throw error;
  });
  return configCache;
}

function webSupported(): boolean {
  return (
    !isNative &&
    window.isSecureContext &&
    'serviceWorker' in navigator &&
    'PushManager' in window &&
    'Notification' in window
  );
}

/** The state of push on this device. */
export async function pushState(): Promise<PushState> {
  try {
    if (isNative) {
      if (!androidPushBuilt || !(await pushConfig()).android) return 'unsupported';
      const permission = (await PushNotifications.checkPermissions()).receive;
      if (permission === 'denied') return 'blocked';
      const token = (await Preferences.get({ key: TOKEN_KEY })).value;
      return permission === 'granted' && token ? 'on' : 'off';
    }
    if (!webSupported() || !(await pushConfig()).webPublicKey) return 'unsupported';
    if (Notification.permission === 'denied') return 'blocked';
    const registration = await navigator.serviceWorker.getRegistration(SW_URL);
    const subscription = await registration?.pushManager.getSubscription();
    return Notification.permission === 'granted' && subscription ? 'on' : 'off';
  } catch {
    return 'unsupported';
  }
}

/** Asks for permission and registers this device. Must follow a tap in the browser. */
export async function enablePush(): Promise<PushState> {
  if (isNative) {
    await Preferences.remove({ key: OFF_KEY });
    return registerAndroid(true);
  }
  const key = (await pushConfig()).webPublicKey;
  if (!webSupported() || !key) return 'unsupported';
  const permission = await Notification.requestPermission();
  if (permission !== 'granted') return permission === 'denied' ? 'blocked' : 'off';
  const registration = await navigator.serviceWorker.register(SW_URL);
  await navigator.serviceWorker.ready;
  const subscription =
    (await registration.pushManager.getSubscription()) ??
    (await registration.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: base64UrlToBytes(key),
    }));
  await saveWebSubscription(subscription);
  return 'on';
}

/** Stops push on this device. */
export async function disablePush(): Promise<PushState> {
  if (isNative) {
    await Preferences.set({ key: OFF_KEY, value: '1' });
    await forgetAndroidToken();
    await PushNotifications.unregister().catch(() => undefined);
    return 'off';
  }
  const registration = webSupported()
    ? await navigator.serviceWorker.getRegistration(SW_URL)
    : null;
  const subscription = await registration?.pushManager.getSubscription();
  if (subscription) {
    await api('POST', '/push/subscriptions/remove', { address: subscription.endpoint }).catch(
      () => undefined,
    );
    await subscription.unsubscribe();
  }
  return 'off';
}

/**
 * After signing in or opening the app: tells the server again that this device belongs to the
 * signed-in account (the device may have been used by someone else, or its address changed).
 * On Android it also asks once for permission, the way phone apps do; in a browser it never asks
 * by itself, the person switches push on in the bell or in the settings.
 */
export async function resumePush(): Promise<void> {
  try {
    if (isNative) {
      if (!androidPushBuilt || !(await pushConfig()).android) return;
      if ((await Preferences.get({ key: OFF_KEY })).value) return;
      const asked = !!(await Preferences.get({ key: ASKED_KEY })).value;
      await Preferences.set({ key: ASKED_KEY, value: '1' });
      await registerAndroid(!asked);
      return;
    }
    if (!webSupported() || Notification.permission !== 'granted') return;
    const registration = await navigator.serviceWorker.getRegistration(SW_URL);
    const subscription = await registration?.pushManager.getSubscription();
    if (subscription) await saveWebSubscription(subscription);
  } catch {
    // Push is extra; the bell works without it.
  }
}

/** Before signing out: the next person on this device must not get this account's messages. */
export async function forgetPushBeforeSignOut(): Promise<void> {
  try {
    if (isNative) {
      await forgetAndroidToken();
      return;
    }
    if (!webSupported()) return;
    const registration = await navigator.serviceWorker.getRegistration(SW_URL);
    const subscription = await registration?.pushManager.getSubscription();
    if (subscription) {
      await api('POST', '/push/subscriptions/remove', { address: subscription.endpoint });
    }
  } catch {
    // Signing out goes on regardless.
  }
}

onBeforeSignOut(forgetPushBeforeSignOut);

/**
 * What tapping a message opens: /notifications/open marks it read and goes to its place.
 * Calls `open` with that address (the app navigates without reloading).
 */
export function listenForPushTaps(open: (path: string) => void): () => void {
  if (isNative) {
    if (!androidPushBuilt) return () => undefined;
    const handle = PushNotifications.addListener('pushNotificationActionPerformed', (action) => {
      const data = action.notification.data as { id?: string; url?: string } | undefined;
      if (data?.id) open(openPath(data.id, data.url ?? '/notifications'));
    });
    return () => void handle.then((h) => h.remove());
  }
  if (!('serviceWorker' in navigator)) return () => undefined;
  const onMessage = (event: MessageEvent) => {
    const data = event.data as { type?: string; path?: string } | null;
    if (data?.type === 'push-open' && data.path) open(data.path);
  };
  navigator.serviceWorker.addEventListener('message', onMessage);
  return () => navigator.serviceWorker.removeEventListener('message', onMessage);
}

export function openPath(id: string, to: string): string {
  return `/notifications/open?id=${encodeURIComponent(id)}&to=${encodeURIComponent(to)}`;
}

// ── Android ──

let androidListeners: Promise<void> | null = null;

async function registerAndroid(ask: boolean): Promise<PushState> {
  if (!androidPushBuilt || !(await pushConfig()).android) return 'unsupported';
  let permission = (await PushNotifications.checkPermissions()).receive;
  if (permission === 'prompt' || permission === 'prompt-with-rationale') {
    if (!ask) return 'off';
    permission = (await PushNotifications.requestPermissions()).receive;
  }
  if (permission !== 'granted') return permission === 'denied' ? 'blocked' : 'off';

  await PushNotifications.createChannel({
    id: CHANNEL,
    name: 'Известия',
    description: 'Новите известия от сградите ти',
    importance: 4,
    visibility: 1,
  }).catch(() => undefined);

  androidListeners ??= (async () => {
    await PushNotifications.addListener('registration', async ({ value }) => {
      await api('POST', '/push/subscriptions', { platform: 'android', address: value });
      await Preferences.set({ key: TOKEN_KEY, value });
    });
    await PushNotifications.addListener('registrationError', () => undefined);
  })();
  await androidListeners;

  const registered = new Promise<PushState>((resolve) => {
    const done = PushNotifications.addListener('registration', () => {
      void done.then((h) => h.remove());
      // The listener above saves the token; give it a moment to reach the server.
      setTimeout(() => resolve('on'), 300);
    });
    setTimeout(() => resolve('off'), 15_000);
  });
  await PushNotifications.register();
  return registered;
}

async function forgetAndroidToken(): Promise<void> {
  const token = (await Preferences.get({ key: TOKEN_KEY })).value;
  if (!token) return;
  await api('POST', '/push/subscriptions/remove', { address: token }).catch(() => undefined);
  await Preferences.remove({ key: TOKEN_KEY });
}

// ── Web ──

async function saveWebSubscription(subscription: PushSubscription): Promise<void> {
  const json = subscription.toJSON();
  await api('POST', '/push/subscriptions', {
    platform: 'web',
    address: subscription.endpoint,
    keys: { p256dh: json.keys?.p256dh, auth: json.keys?.auth },
  });
}

function base64UrlToBytes(text: string): Uint8Array<ArrayBuffer> {
  const padded = (text + '='.repeat((4 - (text.length % 4)) % 4))
    .replace(/-/g, '+')
    .replace(/_/g, '/');
  const raw = atob(padded);
  const bytes = new Uint8Array(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
  return bytes;
}
