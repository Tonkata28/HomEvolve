import { ErrorCode, LoginInput, loginSchema } from '@homevolve/shared';
import { zodResolver } from '@hookform/resolvers/zod';
import { useMutation } from '@tanstack/react-query';
import { useEffect } from 'react';
import { useForm } from 'react-hook-form';
import { useLocation } from 'react-router';
import { AuthLayout } from '../../components/AuthLayout';
import { Button } from '../../components/Button';
import { Divider } from '../../components/Divider';
import { FormMessage } from '../../components/FormMessage';
import { hasSocialLogin, SocialButtons } from '../../components/SocialButtons';
import { TextField } from '../../components/TextField';
import { TextLink } from '../../components/TextLink';
import { ApiRequestError } from '../../lib/api-client';
import { errorMessage } from '../../lib/error-message';
import { clearSignOutNotice } from '../../lib/return-to';
import { t } from '../../strings/bg';
import { login, resendVerification } from './auth-api';

/** Sign-in screen (Figma 714:3508; wrong-password state 722:6423). */
export function LoginScreen() {
  const form = useForm<LoginInput>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: '', password: '' },
  });

  const signIn = useMutation({
    mutationFn: async (input: LoginInput) => {
      try {
        await login(input);
      } catch (error) {
        // The account exists but the e-mail was never confirmed: send a fresh link right away.
        if (error instanceof ApiRequestError && error.code === ErrorCode.EMAIL_NOT_VERIFIED) {
          await resendVerification(input.email).catch(() => undefined);
        }
        throw error;
      }
    },
  });

  // Set by the reset-password screen, or after the profile signed the person out on purpose.
  const notice = (useLocation().state as { notice?: string } | null)?.notice;
  useEffect(() => clearSignOutNotice(), []);

  const wrongCredentials =
    signIn.error instanceof ApiRequestError && signIn.error.code === ErrorCode.INVALID_CREDENTIALS;
  const fieldErrors = form.formState.errors;

  return (
    <AuthLayout
      title={t.login.title}
      footer={
        <>
          {t.login.noProfile} <TextLink to="/register">{t.login.register}</TextLink>
        </>
      }
    >
      <form
        noValidate
        onSubmit={form.handleSubmit((input) => signIn.mutate(input))}
        className="flex flex-col"
      >
        {notice && !signIn.isError && (
          <div className="mb-4">
            <FormMessage kind="success">{notice}</FormMessage>
          </div>
        )}
        <div className="flex flex-col gap-4">
          <TextField
            label={t.login.email}
            type="email"
            inputMode="email"
            autoComplete="email"
            autoCapitalize="none"
            placeholder={t.login.emailPlaceholder}
            error={fieldErrors.email?.message}
            {...form.register('email')}
          />
          <TextField
            label={t.login.password}
            type="password"
            autoComplete="current-password"
            placeholder={t.login.passwordPlaceholder}
            error={fieldErrors.password?.message}
            invalid={wrongCredentials}
            {...form.register('password')}
          />
        </div>

        <div className="mt-3 flex min-h-[18px] items-start justify-between gap-3">
          <span role="alert" className="type-caption text-danger">
            {wrongCredentials ? t.login.wrongCredentials : ''}
          </span>
          <TextLink to="/forgot-password" className="type-link shrink-0 pr-[29px]">
            {t.login.forgot}
          </TextLink>
        </div>

        {signIn.isError && !wrongCredentials && (
          <div className="mt-4">
            <FormMessage kind="error">{errorMessage(signIn.error)}</FormMessage>
          </div>
        )}

        <Button type="submit" loading={signIn.isPending} className="mt-6">
          {t.login.submit}
        </Button>
      </form>

      {hasSocialLogin && (
        <div className="mt-5 flex flex-col gap-3.5">
          <Divider label={t.login.orContinueWith} />
          <SocialButtons />
        </div>
      )}
    </AuthLayout>
  );
}
