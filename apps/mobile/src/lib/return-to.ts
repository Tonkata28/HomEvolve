/**
 * Where to go after signing in, for links that need an account (a manager invite).
 * Kept in sessionStorage: it survives the sign-in screens but not closing the tab.
 * Storage can be unavailable (private mode), so every access is guarded.
 *
 * A join link is also kept for a day in localStorage: a new neighbour who scans the QR code first
 * registers, and the link in the confirmation email opens a new tab without this sessionStorage.
 */
const KEY = 'homevolve.returnTo';
const JOIN_KEY = 'homevolve.joinLink';
const JOIN_MS = 24 * 60 * 60 * 1000;

function isJoinPath(path: string): boolean {
  return /^\/join\?code=/.test(path);
}

function peekJoinLink(): string | null {
  const [savedAt, path] = (localStorage.getItem(JOIN_KEY) ?? '').split('|');
  return path && isJoinPath(path) && Date.now() - Number(savedAt) < JOIN_MS ? path : null;
}

/** Account settings are opened explicitly, never resumed automatically after sign-in. */
function isProfilePath(path: string): boolean {
  return /^\/profile(?:[/?#]|$)/.test(path);
}

export function rememberReturnTo(path: string): void {
  if (isProfilePath(path)) {
    clearReturnTo();
    return;
  }
  try {
    sessionStorage.setItem(KEY, path);
    if (isJoinPath(path)) localStorage.setItem(JOIN_KEY, `${Date.now()}|${path}`);
  } catch {
    // Without storage the person simply lands on the home screen.
  }
}

export function peekReturnTo(): string | null {
  try {
    const path = sessionStorage.getItem(KEY);
    // Discard settings remembered by an older version as well.
    if (path && isProfilePath(path)) {
      clearReturnTo();
      return null;
    }
    // Only our own paths; never a full URL to somewhere else.
    return path && path.startsWith('/') && !path.startsWith('//') ? path : peekJoinLink();
  } catch {
    return null;
  }
}

export function clearReturnTo(): void {
  try {
    sessionStorage.removeItem(KEY);
    localStorage.removeItem(JOIN_KEY);
  } catch {
    // nothing to clear
  }
}

/**
 * A sentence for the sign-in screen when the app signs someone out on purpose (password changed,
 * account deleted). Signing out re-renders the protected screen first, which sends the person to
 * sign-in on its own, so the sentence has to wait here rather than travel with our navigation.
 */
let signOutNotice: string | null = null;

export function setSignOutNotice(text: string): void {
  signOutNotice = text;
}

export function peekSignOutNotice(): string | null {
  return signOutNotice;
}

export function clearSignOutNotice(): void {
  signOutNotice = null;
}
