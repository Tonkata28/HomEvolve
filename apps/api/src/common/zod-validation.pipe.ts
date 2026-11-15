import { PipeTransform } from '@nestjs/common';
import { ZodSchema } from 'zod';
import { ApiError } from './api-error';

/**
 * Validates a request body against a shared Zod schema.
 * Usage: `@Body(new ZodValidationPipe(loginSchema)) body: LoginInput`.
 * Unknown properties are dropped, so handlers only ever see declared fields.
 */
export class ZodValidationPipe<T> implements PipeTransform<unknown, T> {
  constructor(private readonly schema: ZodSchema<T>) {}

  transform(value: unknown): T {
    const result = this.schema.safeParse(value);
    if (result.success) {
      return result.data;
    }
    const fields: Record<string, string> = {};
    for (const issue of result.error.issues) {
      const key = issue.path.join('.') || '_';
      // Keep the first message per field; that is the one the form shows.
      fields[key] ??= issue.message;
    }
    throw ApiError.validation(fields);
  }
}
