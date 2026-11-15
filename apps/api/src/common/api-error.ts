import { HttpException, HttpStatus } from '@nestjs/common';
import { ApiErrorBody, ErrorCode } from '@homevolve/shared';

/**
 * The only exception type business code throws.
 * It always produces the shared { code, message, fields? } body.
 */
export class ApiError extends HttpException {
  constructor(status: HttpStatus, code: ErrorCode, message: string, fields?: Record<string, string>) {
    const body: ApiErrorBody = fields ? { code, message, fields } : { code, message };
    super(body, status);
  }

  static invalidCredentials(): ApiError {
    return new ApiError(HttpStatus.UNAUTHORIZED, ErrorCode.INVALID_CREDENTIALS, 'Wrong e-mail or password');
  }

  static unauthenticated(): ApiError {
    return new ApiError(HttpStatus.UNAUTHORIZED, ErrorCode.UNAUTHENTICATED, 'Sign in required');
  }

  static tokenInvalid(): ApiError {
    return new ApiError(HttpStatus.BAD_REQUEST, ErrorCode.TOKEN_INVALID, 'Token is invalid or expired');
  }

  static validation(fields: Record<string, string>): ApiError {
    return new ApiError(HttpStatus.BAD_REQUEST, ErrorCode.VALIDATION_FAILED, 'Validation failed', fields);
  }
}
