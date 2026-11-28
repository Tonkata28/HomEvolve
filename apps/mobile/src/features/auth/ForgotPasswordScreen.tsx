import { EmailOnlyInput, emailOnlySchema } from '@homevolve/shared';
import { zodResolver } from '@hookform/resolvers/zod';
import { useMutation } from '@tanstack/react-query';
import { useForm } from 'react-hook-form';
import { useNavigate } from 'react-router';
import { AuthLayout } from '../../components/AuthLayout';
import { Button } from '../../components/Button';
import { FormMessage } from '../../components/FormMessage';
import { TextField } from '../../components/TextField';
import { TextLink } from '../../components/TextLink';
import { errorMessage } from '../../lib/error-message';
import { t } from '../../strings';
import { requestPasswordReset } from './auth-api';

/** "Forgotten password" (Figma 714:3609): asks for the e-mail and sends a six-digit code. */
export function ForgotPasswordScreen() {
  const navigate = useNavigate();
  const form = useForm<EmailOnlyInput>({
    resolver: zodResolver(emailOnlySchema),
    defaultValues: { email: '' },
  });

  const sendCode = useMutation({
    mutationFn: (input: EmailOnlyInput) => requestPasswordReset(input.email),
    // The server answers the same whether or not the e-mail exists, so we always move on.
    onSuccess: (_result, input) => navigate('/reset-password', { state: { email: input.email } }),
  });

  return (
    <AuthLayout
      title={t.forgot.title}
      description={t.forgot.body}
      footer={
        <>
          {t.forgot.remembered} <TextLink to="/login">{t.forgot.backToLogin}</TextLink>
        </>
      }
    >
      <form
        noValidate
        onSubmit={form.handleSubmit((input) => sendCode.mutate(input))}
        className="flex flex-col gap-6"
      >
        <TextField
          label={t.forgot.email}
          type="email"
          inputMode="email"
          autoComplete="email"
          autoCapitalize="none"
          placeholder={t.forgot.emailPlaceholder}
          error={form.formState.errors.email?.message}
          {...form.register('email')}
        />
        {sendCode.isError && <FormMessage kind="error">{errorMessage(sendCode.error)}</FormMessage>}
        <Button type="submit" loading={sendCode.isPending}>
          {t.forgot.submit}
        </Button>
      </form>
    </AuthLayout>
  );
}
