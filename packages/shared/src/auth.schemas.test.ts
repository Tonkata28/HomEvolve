import { describe, expect, it } from 'vitest';
import { loginSchema, registerFormSchema, resetPasswordSchema } from './auth.schemas';

const validRegistration = {
  fullName: 'Мария Иванова',
  email: 'Maria.Ivanova@Example.com ',
  password: 'correct-horse',
  passwordRepeat: 'correct-horse',
  acceptedTerms: true as const,
};

describe('registerFormSchema', () => {
  it('accepts a valid form and normalises the e-mail', () => {
    const result = registerFormSchema.parse(validRegistration);
    expect(result.email).toBe('maria.ivanova@example.com');
  });

  it('rejects an invalid e-mail with the message from the design', () => {
    const result = registerFormSchema.safeParse({ ...validRegistration, email: 'maria.ivanova@abv' });
    expect(result.success).toBe(false);
    expect(result.error?.flatten().fieldErrors.email).toContain('Невалиден имейл');
  });

  it('rejects passwords that do not match', () => {
    const result = registerFormSchema.safeParse({ ...validRegistration, passwordRepeat: 'other' });
    expect(result.error?.flatten().fieldErrors.passwordRepeat).toContain('Паролите не съвпадат');
  });

  it('requires the terms to be accepted', () => {
    const result = registerFormSchema.safeParse({ ...validRegistration, acceptedTerms: false });
    expect(result.success).toBe(false);
  });
});

describe('loginSchema', () => {
  it('requires a password', () => {
    expect(loginSchema.safeParse({ email: 'a@b.bg', password: '' }).success).toBe(false);
  });
});

describe('resetPasswordSchema', () => {
  it('accepts only a six-digit code', () => {
    const base = { email: 'a@b.bg', newPassword: 'long-enough' };
    expect(resetPasswordSchema.safeParse({ ...base, code: '123456' }).success).toBe(true);
    expect(resetPasswordSchema.safeParse({ ...base, code: '12345a' }).success).toBe(false);
  });
});
