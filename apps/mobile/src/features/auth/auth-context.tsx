import { UserDto } from '@homevolve/shared';
import { useQueryClient } from '@tanstack/react-query';
import { createContext, ReactNode, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { ApiRequestError, onSessionChange, refreshSession } from '../../lib/api-client';

type AuthState =
  | { status: 'loading'; user: null }
  | { status: 'signedOut'; user: null }
  /** Someone is signed in on this device, but the server cannot be reached to go in. */
  | { status: 'offline'; user: null }
  | { status: 'signedIn'; user: UserDto };

/** How often the start is tried again by itself while there is no connection. */
const RETRY_MS = 5000;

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

    // Only „no session“ and a refused one lead to sign-in. No network, a busy or a failing server
    // say nothing about the session, which is still stored: wait and try again.
    const restore = () =>
      refreshSession().catch((error: unknown) =>
        error instanceof ApiRequestError ? ('unreachable' as const) : null,
      );
    let timer: number | undefined;
    const again = () => {
      window.clearTimeout(timer);
      void restore().then((session) => {
        if (cancelled) return;
        waiting = session === 'unreachable';
        if (session === 'unreachable') timer = window.setTimeout(again, RETRY_MS);
        else if (!session)
          setState((s) => (s.status === 'offline' ? { status: 'signedOut', user: null } : s));
      });
    };
    let waiting = false;
    const online = () => waiting && again();
    window.addEventListener('online', online);

    Promise.all([restore(), splashDelay]).then(([session]) => {
      if (cancelled) return;
      if (session === 'unreachable') {
        waiting = true;
        setState((s) => (s.status === 'loading' ? { status: 'offline', user: null } : s));
        timer = window.setTimeout(again, RETRY_MS);
        return;
      }
      // refreshSession already notified the listener on success; this covers "no session".
      // Only while still starting: a sign-in made during the splash must not be undone here.
      if (!session)
        setState((s) => (s.status === 'loading' ? { status: 'signedOut', user: null } : s));
    });

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
      window.removeEventListener('online', online);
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
