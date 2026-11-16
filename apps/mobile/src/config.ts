/** Build-time configuration (see .env.example). */
export const config = {
  apiUrl: (import.meta.env.VITE_API_URL as string | undefined) ?? 'http://localhost:3000/api',
  enableGoogleLogin: import.meta.env.VITE_ENABLE_GOOGLE_LOGIN === 'true',
  enableFacebookLogin: import.meta.env.VITE_ENABLE_FACEBOOK_LOGIN === 'true',
  /**
   * Public address of the web app, used in links people share (join links).
   * The Android app runs from https://localhost, so its build must set VITE_APP_WEB_URL;
   * in the browser the page's own address is right.
   */
  webUrl: ((import.meta.env.VITE_APP_WEB_URL as string | undefined) || window.location.origin).replace(/\/$/, ''),
} as const;

/** A link that opens the join flow with the code already filled in. */
export function joinLink(code: string): string {
  return `${config.webUrl}/join?code=${encodeURIComponent(code)}`;
}
