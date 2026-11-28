import { ErrorCode, ResetPasswordFormInput, resetPasswordFormSchema } from '@homevolve/shared';
import { useMutation } from '@tanstack/react-query';
import { useForm } from 'react-hook-form';
import { Navigate, useLocation, useNavigate } from 'react-router';
import { AuthLayout } from '../../components/AuthLayout';
import { Button } from '../../components/Button';
import { FormMessage } from '../../components/FormMessage';
import { TextField } from '../../components/TextField';
import { TextLink } from '../../components/TextLink';
import { ApiRequestError } from '../../lib/api-client';
import { errorMessage } from '../../lib/error-message';
import { passwordRepeatResolver } from '../../lib/password-repeat-resolver';
import { t } from '../../strings';
import { resetPassword } from './auth-api';

/**
 * Second step of "forgotten password": the code from the e-mail plus the new password.
 * No Figma frame exists for it yet; it is assembled from the shared sign-in elements.
 */
export function ResetPasswordScreen() {
  const navigate = useNavigate();
  const email = (useLocation().state as { email?: string } | null)?.email;

  const form = useForm<ResetPasswordFormInput>({
    resolver: passwordRepeatResolver<ResetPasswordFormInput>(
      resetPasswordFormSchema,
      'newPassword',
    ),
    defaultValues: { email: email ?? '', code: '', newPassword: '', passwordRepeat: '' },
  });

  const save = useMutation({
    mutationFn: ({ passwordRepeat: _repeat, ...input }: ResetPasswordFormInput) =>
      resetPassword(input),
    onSuccess: () => navigate('/login', { replace: true, state: { notice: t.reset.done } }),
    onError: (error) => {
      if (error instanceof ApiRequestError && error.code === ErrorCode.TOKEN_INVALID) {
        form.setError('code', { message: t.reset.wrongCode });
      }
    },
  });

  if (!email) {
    return <Navigate to="/forgot-password" replace />;
  }

  const errors = form.formState.errors;
  const wrongCode =
    save.error instanceof ApiRequestError && save.error.code === ErrorCode.TOKEN_INVALID;

  return (
    <AuthLayout
      title={t.reset.title}
      description={t.reset.body(email)}
      footer={
        <>
          {t.reset.noCode} <TextLink to="/forgot-password">{t.reset.sendAgain}</TextLink>
        </>
      }
    >
      <form
        noValidate
        onSubmit={form.handleSubmit((input) => save.mutate(input))}
        className="flex flex-col"
      >
        <div className="flex flex-col gap-2.5">
          <TextField
            label={t.reset.code}
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={6}
            placeholder={t.reset.codePlaceholder}
            error={errors.code?.message}
            {...form.register('code')}
          />
          <TextField
            label={t.reset.password}
            type="password"
            autoComplete="new-password"
            placeholder={t.reset.passwordPlaceholder}
            error={errors.newPassword?.message}
            {...form.register('newPassword')}
          />
          <TextField
            label={t.reset.passwordRepeat}
            type="password"
            autoComplete="new-password"
            placeholder={t.reset.passwordRepeatPlaceholder}
            error={errors.passwordRepeat?.message}
            {...form.register('passwordRepeat')}
          />
        </div>

        {save.isError && !wrongCode && (
          <div className="mt-4">
            <FormMessage kind="error">{errorMessage(save.error)}</FormMessage>
          </div>
        )}

        <Button type="submit" loading={save.isPending} className="mt-6">
          {t.reset.submit}
        </Button>
      </form>
    </AuthLayout>
  );
}
