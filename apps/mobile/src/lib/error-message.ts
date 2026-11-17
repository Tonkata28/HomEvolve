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

/** Like errorMessage, but a form error from the server ("Попълни …") is shown as it came. */
export function fieldErrorMessage(error: unknown): string {
  if (error instanceof ApiRequestError && Object.keys(error.fields).length) {
    return Object.values(error.fields)[0]!;
  }
  return errorMessage(error);
}
