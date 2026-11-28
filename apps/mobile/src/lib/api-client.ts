import { ApiErrorBody, ErrorCode, SessionDto } from '@homevolve/shared';
import { config } from '../config';
import { tokenStore } from './token-store';
import { lang } from '../strings';
import { englishLabels } from './server-labels';

/** Thrown for every failed API call, so screens handle one error type. */
export class ApiRequestError extends Error {
  constructor(
    readonly status: number,
    /** A shared ErrorCode, or 'NETWORK' when the server could not be reached. */
    readonly code: ErrorCode | 'NETWORK',
    readonly fields: Record<string, string> = {},
  ) {
    super(code);
    this.name = 'ApiRequestError';
  }
}

type SessionListener = (session: SessionDto | null) => void;

let accessToken: string | null = null;
let sessionListener: SessionListener = () => {};
/** One refresh at a time: parallel requests that hit 401 all wait for the same call. */
let refreshInFlight: Promise<SessionDto | null> | null = null;

/** The auth provider subscribes here to learn when the session changes or ends. */
export function onSessionChange(listener: SessionListener): void {
  sessionListener = listener;
}

/**
 * The current access token for the real-time line (lib/realtime.ts), refreshed first if missing.
 * Returns null when signed out.
 */
export async function currentAccessToken(): Promise<string | null> {
  if (accessToken) return accessToken;
  const session = await refreshSession().catch(() => null);
  return session?.accessToken ?? null;
}

/** Called when the real-time line says the token expired: get a fresh one. */
export async function renewAccessToken(): Promise<string | null> {
  const session = await refreshSession().catch(() => null);
  return session?.accessToken ?? null;
}

/** Remembers a session returned by login, verification or refresh. */
export async function adoptSession(session: SessionDto): Promise<void> {
  accessToken = session.accessToken;
  await tokenStore.set(session.refreshToken);
  sessionListener(session);
}

export async function dropSession(): Promise<void> {
  window.sessionStorage.removeItem('profile-change');
  accessToken = null;
  await tokenStore.clear();
  sessionListener(null);
}

/** Uses the stored refresh token to get a fresh session; returns null when signed out. */
export function refreshSession(): Promise<SessionDto | null> {
  refreshInFlight ??= (async () => {
    try {
      const refreshToken = await tokenStore.get();
      if (!refreshToken) return null;
      const session = await rawRequest<SessionDto>('POST', '/auth/refresh', { refreshToken });
      await adoptSession(session);
      return session;
    } catch (error) {
      // An unreachable server is not a sign-out: keep the token and let the caller retry later.
      if (error instanceof ApiRequestError && error.code === 'NETWORK') throw error;
      await dropSession();
      return null;
    } finally {
      refreshInFlight = null;
    }
  })();
  return refreshInFlight;
}

export async function signOut(): Promise<void> {
  const refreshToken = await tokenStore.get();
  if (refreshToken) {
    // Best effort: the local session ends even if the server cannot be reached.
    await rawRequest('POST', '/auth/logout', { refreshToken }).catch(() => undefined);
  }
  await dropSession();
}

/**
 * Calls the API. Adds the access token, and on 401 refreshes the session once and retries.
 * Returns undefined for responses without a body (204 and 202).
 */
export async function api<T>(method: string, path: string, body?: unknown): Promise<T> {
  try {
    return await rawRequest<T>(method, path, body, accessToken);
  } catch (error) {
    const expired =
      error instanceof ApiRequestError &&
      error.code === ErrorCode.UNAUTHENTICATED &&
      accessToken !== null;
    if (!expired) throw error;

    const session = await refreshSession();
    if (!session) throw error;
    return rawRequest<T>(method, path, body, session.accessToken);
  }
}

/** Downloads a file (e.g. the CSV report) with the same sign-in and token refresh as api(). */
export async function apiFile(path: string): Promise<Blob> {
  const send = async (token: string | null) => {
    try {
      return await fetch(`${config.apiUrl}${path}`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
    } catch {
      throw new ApiRequestError(0, 'NETWORK');
    }
  };
  let response = await send(accessToken);
  if (response.status === 401 && accessToken !== null) {
    const session = await refreshSession();
    if (session) response = await send(session.accessToken);
  }
  if (!response.ok) throw new ApiRequestError(response.status, ErrorCode.INTERNAL);
  return response.blob();
}

async function rawRequest<T>(
  method: string,
  path: string,
  body?: unknown,
  token?: string | null,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${config.apiUrl}${path}`, {
      method,
      headers: {
        ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiRequestError(0, 'NETWORK');
  }

  if (response.ok) {
    const text = await response.text();
    const data = text ? JSON.parse(text) : undefined;
    return (lang === 'en' ? englishLabels(data) : data) as T;
  }

  const errorBody = (await response.json().catch(() => null)) as ApiErrorBody | null;
  throw new ApiRequestError(
    response.status,
    errorBody?.code ?? ErrorCode.INTERNAL,
    errorBody?.fields,
  );
}
