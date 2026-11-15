import { t } from '../strings/bg';
import { ApiRequestError } from './api-client';

/** Turns any thrown value into a sentence the person can act on. */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiRequestError) {
    if (error.code === 'NETWORK') return t.errors.network;
    const known = t.errors as Record<string, string>;
    return known[error.code] ?? t.errors.unknown;
  }
  return t.errors.unknown;
}
