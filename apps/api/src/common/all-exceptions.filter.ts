import { ArgumentsHost, Catch, ExceptionFilter, HttpException, HttpStatus, Logger } from '@nestjs/common';
import { ApiErrorBody, ErrorCode } from '@homevolve/shared';
import type { Response } from 'express';

/**
 * Turns every error into the shared error body.
 * Unexpected errors are logged in full but the client only sees a generic INTERNAL code,
 * so stack traces and database details never leak.
 */
@Catch()
export class AllExceptionsFilter implements ExceptionFilter {
  private readonly logger = new Logger(AllExceptionsFilter.name);

  catch(exception: unknown, host: ArgumentsHost): void {
    const response = host.switchToHttp().getResponse<Response>();

    if (exception instanceof HttpException) {
      const status = exception.getStatus();
      response.status(status).json(this.toBody(status, exception.getResponse()));
      return;
    }

    this.logger.error('Unhandled error', exception instanceof Error ? exception.stack : String(exception));
    const body: ApiErrorBody = { code: ErrorCode.INTERNAL, message: 'Internal server error' };
    response.status(HttpStatus.INTERNAL_SERVER_ERROR).json(body);
  }

  private toBody(status: number, payload: string | object): ApiErrorBody {
    if (typeof payload === 'object' && 'code' in payload && 'message' in payload) {
      return payload as ApiErrorBody;
    }
    // Errors raised by the framework itself (unknown route, throttling, malformed JSON).
    const message = typeof payload === 'string' ? payload : String((payload as { message?: unknown }).message ?? 'Error');
    return { code: codeForStatus(status), message };
  }
}

function codeForStatus(status: number): ErrorCode {
  switch (status) {
    case HttpStatus.UNAUTHORIZED:
      return ErrorCode.UNAUTHENTICATED;
    case HttpStatus.FORBIDDEN:
      return ErrorCode.FORBIDDEN;
    case HttpStatus.NOT_FOUND:
      return ErrorCode.NOT_FOUND;
    case HttpStatus.TOO_MANY_REQUESTS:
      return ErrorCode.RATE_LIMITED;
    case HttpStatus.BAD_REQUEST:
      return ErrorCode.VALIDATION_FAILED;
    default:
      return ErrorCode.INTERNAL;
  }
}
