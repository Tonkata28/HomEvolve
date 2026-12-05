import { UserDto } from '@homevolve/shared';
import { useQueryClient } from '@tanstack/react-query';
import { createContext, ReactNode, useContext, useEffect, useMemo, useRef, useState } from 'react';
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
  const queryClient = useQueryClient();
  // Whose data the cache holds. On a shared phone the next person must never see the last one's
  // buildings, chats or fees, not even for the moment before the screens reload.
  const cachedFor = useRef<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    const splashDelay = new Promise((resolve) => setTimeout(resolve, MIN_SPLASH_MS));

    onSessionChange((session) => {
      if (cancelled) return;
      const userId = session?.user.id ?? null;
      if (userId !== cachedFor.current) {
        queryClient.clear();
        cachedFor.current = userId;
      }
      setState(
        session ? { status: 'signedIn', user: session.user } : { status: 'signedOut', user: null },
      );
    });

    Promise.all([refreshSession().catch(() => null), splashDelay]).then(([session]) => {
      if (cancelled) return;
      // refreshSession already notified the listener on success; this covers "no session".
      // Only while still starting: a sign-in made during the splash must not be undone here.
      if (!session)
        setState((s) => (s.status === 'loading' ? { status: 'signedOut', user: null } : s));
    });

    return () => {
      cancelled = true;
      onSessionChange(() => {});
    };
  }, [queryClient]);

  const value = useMemo(() => state, [state]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const state = useContext(AuthContext);
  if (!state) throw new Error('useAuth must be used inside <AuthProvider>');
  return state;
}
