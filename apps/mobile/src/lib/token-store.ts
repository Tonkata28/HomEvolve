import { Capacitor } from '@capacitor/core';
import { Preferences } from '@capacitor/preferences';

/**
 * Keeps the refresh token between launches.
 * The short-lived access token is never persisted; it lives in memory only (see api-client.ts).
 *
 * Android: app-private preferences. Web: localStorage.
 * TODO(security): move the Android value to hardware-backed secure storage before a public release.
 */
const KEY = 'homevolve.refreshToken';
const isNative = Capacitor.isNativePlatform();

export const tokenStore = {
  async get(): Promise<string | null> {
    if (isNative) {
      return (await Preferences.get({ key: KEY })).value;
    }
    return window.localStorage.getItem(KEY);
  },

  async set(refreshToken: string): Promise<void> {
    if (isNative) {
      await Preferences.set({ key: KEY, value: refreshToken });
      return;
    }
    window.localStorage.setItem(KEY, refreshToken);
  },

  async clear(): Promise<void> {
    if (isNative) {
      await Preferences.remove({ key: KEY });
      return;
    }
    window.localStorage.removeItem(KEY);
  },
};
