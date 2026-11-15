/** Build-time configuration (see .env.example). */
export const config = {
  apiUrl: (import.meta.env.VITE_API_URL as string | undefined) ?? 'http://localhost:3000/api',
  enableGoogleLogin: import.meta.env.VITE_ENABLE_GOOGLE_LOGIN === 'true',
  enableFacebookLogin: import.meta.env.VITE_ENABLE_FACEBOOK_LOGIN === 'true',
} as const;
