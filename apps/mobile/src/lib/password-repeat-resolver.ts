import { zodResolver } from '@hookform/resolvers/zod';
import { FieldValues, Resolver } from 'react-hook-form';
import { ZodTypeAny } from 'zod';
import { t } from '../strings';

const MISMATCH_MESSAGE = t.extra.passwordMismatch;

/**
 * Form validation for screens with a "repeat the password" field.
 *
 * A Zod cross-field rule only runs once every single field is valid, so on its own it would
 * hide "passwords do not match" while, say, the e-mail is still wrong. The design shows all
 * problems together, so the comparison is done here, independently of the other fields.
 */
export function passwordRepeatResolver<T extends FieldValues>(
  schema: ZodTypeAny,
  passwordField: keyof T & string,
): Resolver<T> {
  const base = zodResolver(schema) as unknown as Resolver<T>;

  return async (values, context, options) => {
    const result = await base(values, context, options);
    const repeat = (values as Record<string, unknown>).passwordRepeat;

    if (repeat === values[passwordField] || 'passwordRepeat' in result.errors) {
      return result;
    }
    return {
      values: {},
      errors: {
        ...result.errors,
        passwordRepeat: { type: 'validate', message: MISMATCH_MESSAGE },
      },
    } as Awaited<ReturnType<Resolver<T>>>;
  };
}
