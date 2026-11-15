import { z } from 'zod';

/**
 * Validation rules for the account flows.
 * The same schemas run in the app (instant feedback) and in the API (the real check).
 * Messages are in Bulgarian because they are shown to the user as they are.
 */

export const PASSWORD_MIN_LENGTH = 8;
export const PASSWORD_MAX_LENGTH = 128;
export const RESET_CODE_LENGTH = 6;

const email = z
  .string({ required_error: 'Въведи имейл' })
  .trim()
  .toLowerCase()
  .min(1, 'Въведи имейл')
  .max(254, 'Невалиден имейл')
  .email('Невалиден имейл');

const newPassword = z
  .string({ required_error: 'Въведи парола' })
  .min(PASSWORD_MIN_LENGTH, `Поне ${PASSWORD_MIN_LENGTH} символа`)
  .max(PASSWORD_MAX_LENGTH, `Най-много ${PASSWORD_MAX_LENGTH} символа`);

export const registerSchema = z.object({
  fullName: z
    .string({ required_error: 'Въведи име и фамилия' })
    .trim()
    .min(2, 'Въведи име и фамилия')
    .max(120, 'Името е твърде дълго'),
  email,
  password: newPassword,
  acceptedTerms: z.literal(true, {
    errorMap: () => ({ message: 'Нужно е съгласие с условията' }),
  }),
});

/** Registration form: adds the "repeat password" field, which the API never sees. */
export const registerFormSchema = registerSchema
  .extend({ passwordRepeat: z.string() })
  .refine((data) => data.password === data.passwordRepeat, {
    path: ['passwordRepeat'],
    message: 'Паролите не съвпадат',
  });

export const loginSchema = z.object({
  email,
  password: z.string({ required_error: 'Въведи парола' }).min(1, 'Въведи парола'),
});

export const emailOnlySchema = z.object({ email });

export const verifyEmailSchema = z.object({
  token: z.string().min(20).max(200),
});

export const resetPasswordSchema = z.object({
  email,
  code: z
    .string({ required_error: 'Въведи кода' })
    .trim()
    .regex(new RegExp(`^\\d{${RESET_CODE_LENGTH}}$`), `Кодът е от ${RESET_CODE_LENGTH} цифри`),
  newPassword,
});

export const resetPasswordFormSchema = resetPasswordSchema
  .extend({ passwordRepeat: z.string() })
  .refine((data) => data.newPassword === data.passwordRepeat, {
    path: ['passwordRepeat'],
    message: 'Паролите не съвпадат',
  });

export const refreshSchema = z.object({
  refreshToken: z.string().min(20).max(200),
});

export const deleteAccountSchema = z.object({
  password: z.string().min(1, 'Въведи парола'),
});

export type RegisterInput = z.infer<typeof registerSchema>;
export type RegisterFormInput = z.infer<typeof registerFormSchema>;
export type LoginInput = z.infer<typeof loginSchema>;
export type EmailOnlyInput = z.infer<typeof emailOnlySchema>;
export type VerifyEmailInput = z.infer<typeof verifyEmailSchema>;
export type ResetPasswordInput = z.infer<typeof resetPasswordSchema>;
export type ResetPasswordFormInput = z.infer<typeof resetPasswordFormSchema>;
export type RefreshInput = z.infer<typeof refreshSchema>;
export type DeleteAccountInput = z.infer<typeof deleteAccountSchema>;

/** What the API returns about the signed-in person. */
export interface UserDto {
  id: string;
  email: string;
  fullName: string;
  emailVerified: boolean;
}

/** Returned by login, e-mail verification and token refresh. */
export interface SessionDto {
  accessToken: string;
  refreshToken: string;
  user: UserDto;
}
