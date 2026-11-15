import { RegistrationResult } from './auth-api';

/**
 * Remembers a registration that is waiting for e-mail confirmation.
 * Kept for the browser session only, so reloading the "confirm your e-mail" screen still works
 * but nothing lingers once the tab or app is closed.
 */
const KEY = 'homevolve.pendingRegistration';

export function savePendingRegistration(registration: RegistrationResult): void {
  window.sessionStorage.setItem(KEY, JSON.stringify(registration));
}

export function loadPendingRegistration(): RegistrationResult | null {
  try {
    const raw = window.sessionStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as RegistrationResult) : null;
  } catch {
    return null;
  }
}

export function clearPendingRegistration(): void {
  window.sessionStorage.removeItem(KEY);
}
