/**
 * Machine-readable error codes returned by the API.
 * The app maps each code to a Bulgarian message; the API never sends UI text.
 */
export const ErrorCode = {
  VALIDATION_FAILED: 'VALIDATION_FAILED',
  INVALID_CREDENTIALS: 'INVALID_CREDENTIALS',
  EMAIL_NOT_VERIFIED: 'EMAIL_NOT_VERIFIED',
  EMAIL_TAKEN: 'EMAIL_TAKEN',
  TOKEN_INVALID: 'TOKEN_INVALID',
  UNAUTHENTICATED: 'UNAUTHENTICATED',
  FORBIDDEN: 'FORBIDDEN',
  NOT_FOUND: 'NOT_FOUND',
  RATE_LIMITED: 'RATE_LIMITED',
  JOIN_CODE_NOT_FOUND: 'JOIN_CODE_NOT_FOUND',
  ALREADY_JOINED: 'ALREADY_JOINED',
  REQUEST_EXISTS: 'REQUEST_EXISTS',
  REQUEST_NOT_PENDING: 'REQUEST_NOT_PENDING',
  ALREADY_MANAGED: 'ALREADY_MANAGED',
  DUPLICATE_DOCUMENT: 'DUPLICATE_DOCUMENT',
  LOW_CASH: 'LOW_CASH',
  INTERNAL: 'INTERNAL',
} as const;

export type ErrorCode = (typeof ErrorCode)[keyof typeof ErrorCode];

/** The single error shape every API endpoint uses. */
export interface ApiErrorBody {
  code: ErrorCode;
  /** Short English description for developers and logs, not for the UI. */
  message: string;
  /** Field name -> validation message, present only for VALIDATION_FAILED. */
  fields?: Record<string, string>;
}
