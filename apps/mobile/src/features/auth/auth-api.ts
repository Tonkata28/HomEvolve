import {
  LoginInput,
  RegisterInput,
  ResetPasswordInput,
  SessionDto,
} from '@homevolve/shared';
import { adoptSession, api } from '../../lib/api-client';
import { lang } from '../../strings';

/** Thin, typed wrappers around the /auth endpoints. Screens never build URLs themselves. */

export interface RegistrationResult {
  email: string;
  waitToken: string;
}

export async function login(input: LoginInput): Promise<void> {
  await adoptSession(await api<SessionDto>('POST', '/auth/login', input));
}

export function register(input: RegisterInput): Promise<RegistrationResult> {
  // The confirmation e-mail goes out in the language the app is shown in.
  return api<RegistrationResult>('POST', '/auth/register', { ...input, language: lang });
}

export function resendVerification(email: string): Promise<void> {
  return api<void>('POST', '/auth/resend-verification', { email });
}

export async function verifyEmail(token: string): Promise<void> {
  await adoptSession(await api<SessionDto>('POST', '/auth/verify-email', { token }));
}

/** Returns true once the e-mail has been confirmed and this device is signed in. */
export async function completeRegistration(waitToken: string): Promise<boolean> {
  const session = await api<SessionDto | undefined>('POST', '/auth/complete-registration', { waitToken });
  if (!session) return false;
  await adoptSession(session);
  return true;
}

export function requestPasswordReset(email: string): Promise<void> {
  return api<void>('POST', '/auth/forgot-password', { email });
}

export function resetPassword(input: ResetPasswordInput): Promise<void> {
  return api<void>('POST', '/auth/reset-password', input);
}
