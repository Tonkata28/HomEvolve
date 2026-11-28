import { UserDto } from '@homevolve/shared';
import { createContext, ReactNode, useContext, useEffect, useMemo, useState } from 'react';
import { onSessionChange, refreshSession } from '../../lib/api-client';

type AuthState =
  | { status: 'loading'; user: null }
  | { status: 'signedOut'; user: null }
  | { status: 'signedIn'; user: UserDto };

const AuthContext = createContext<AuthState | null>(null);

/** Shortest time the splash screen stays up, so it does not flash by on a fast start. */
const MIN_SPLASH_MS = 500;

/**
 * Holds who is signed in. On start it restores the session from the stored refresh token;
 * afterwards it follows every session change reported by the API client.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({ status: 'loading', user: null });

  useEffect(() => {
    let cancelled = false;
    const splashDelay = new Promise((resolve) => setTimeout(resolve, MIN_SPLASH_MS));

    onSessionChange((session) => {
      if (cancelled) return;
      setState(
        session ? { status: 'signedIn', user: session.user } : { status: 'signedOut', user: null },
      );
    });

    Promise.all([refreshSession().catch(() => null), splashDelay]).then(([session]) => {
      if (cancelled) return;
      // refreshSession already notified the listener on success; this covers "no session".
      if (!session) setState({ status: 'signedOut', user: null });
    });

    return () => {
      cancelled = true;
      onSessionChange(() => {});
    };
  }, []);

  const value = useMemo(() => state, [state]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const state = useContext(AuthContext);
  if (!state) throw new Error('useAuth must be used inside <AuthProvider>');
  return state;
}
