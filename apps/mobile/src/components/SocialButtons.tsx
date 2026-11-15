import { config } from '../config';

/**
 * "Continue with Google / Facebook" (Figma 714:3528, 714:3535).
 * A provider's button is rendered only when that provider is switched on in the build,
 * so the app never shows a sign-in option that does not work.
 * Logos keep their official brand colours, as the providers require.
 */
export function SocialButtons() {
  if (!hasSocialLogin) return null;

  return (
    <div className="flex gap-4">
      {config.enableGoogleLogin && (
        <SocialButton label="Google">
          <GoogleLogo />
        </SocialButton>
      )}
      {config.enableFacebookLogin && (
        <SocialButton label="Facebook">
          <FacebookLogo />
        </SocialButton>
      )}
    </div>
  );
}

export const hasSocialLogin = config.enableGoogleLogin || config.enableFacebookLogin;

function SocialButton({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <button
      type="button"
      className="type-button-secondary flex h-[52px] min-w-0 flex-1 items-center justify-center gap-2.5 rounded-pill bg-surface px-2 text-text active:bg-action-soft"
    >
      {children}
      {label}
    </button>
  );
}

function GoogleLogo() {
  return (
    <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24">
      <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92a5.06 5.06 0 0 1-2.2 3.32v2.77h3.57c2.08-1.92 3.27-4.74 3.27-8.1Z" />
      <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84A11 11 0 0 0 12 23Z" />
      <path fill="#FBBC05" d="M5.84 14.09a6.6 6.6 0 0 1 0-4.18V7.07H2.18a11 11 0 0 0 0 9.86l3.66-2.84Z" />
      <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1A11 11 0 0 0 2.18 7.07l3.66 2.84C6.71 7.31 9.14 5.38 12 5.38Z" />
    </svg>
  );
}

function FacebookLogo() {
  return (
    <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24">
      <path fill="#1877F2" d="M24 12a12 12 0 1 0-13.88 11.85v-8.38H7.08V12h3.04V9.36c0-3 1.8-4.67 4.54-4.67 1.31 0 2.68.24 2.68.24v2.95h-1.5c-1.5 0-1.96.93-1.96 1.87V12h3.33l-.53 3.47h-2.8v8.38A12 12 0 0 0 24 12Z" />
    </svg>
  );
}
