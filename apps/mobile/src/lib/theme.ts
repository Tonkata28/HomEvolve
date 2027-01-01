import { Capacitor } from '@capacitor/core';
import { StatusBar, Style } from '@capacitor/status-bar';

/**
 * Light or dark colours. Saved on this device, so the choice survives closing the app and signing
 * out and in again. Light is the default until the person switches in Profile → Preferences.
 * public/theme.js sets the same attribute before the first paint, so the app never flashes white.
 */
export type Theme = 'light' | 'dark';

const KEY = 'homevolve.theme';

export function currentTheme(): Theme {
  try {
    return localStorage.getItem(KEY) === 'dark' ? 'dark' : 'light';
  } catch {
    return 'light';
  }
}

/** Puts the theme on the page, the browser bar colour and, on Android, the status bar icons. */
export function applyTheme(theme: Theme = currentTheme()): void {
  const root = document.documentElement;
  root.dataset.theme = theme;
  const bg = getComputedStyle(root).getPropertyValue('--color-bg').trim();
  if (bg) document.querySelector('meta[name="theme-color"]')?.setAttribute('content', bg);
  if (Capacitor.isNativePlatform()) {
    // Style.Dark means light icons, for a dark background.
    StatusBar.setStyle({ style: theme === 'dark' ? Style.Dark : Style.Light }).catch(() => {
      /* an older app build without the plugin keeps its default icons */
    });
  }
}

export function setTheme(theme: Theme): void {
  try {
    localStorage.setItem(KEY, theme);
  } catch {
    /* private mode: the choice lasts until reload */
  }
  applyTheme(theme);
}
