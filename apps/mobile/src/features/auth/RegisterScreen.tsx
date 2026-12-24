import { ErrorCode, RegisterFormInput, registerFormSchema } from '@homevolve/shared';
import { useMutation } from '@tanstack/react-query';
import { useForm } from 'react-hook-form';
import { useNavigate } from 'react-router';
import { AuthLayout } from '../../components/AuthLayout';
import { Button } from '../../components/Button';
import { Checkbox } from '../../components/Checkbox';
import { Divider } from '../../components/Divider';
import { FormMessage } from '../../components/FormMessage';
import { hasSocialLogin, SocialButtons } from '../../components/SocialButtons';
import { TextField } from '../../components/TextField';
import { TextLink } from '../../components/TextLink';
import { ApiRequestError } from '../../lib/api-client';
import { errorMessage } from '../../lib/error-message';
import { passwordRepeatResolver } from '../../lib/password-repeat-resolver';
import { t } from '../../strings';
import { register as registerAccount } from './auth-api';
import { savePendingRegistration } from './pending-registration';

/** Registration screen (Figma 714:3548; error state 722:6464). */
export function RegisterScreen() {
  const navigate = useNavigate();
  const form = useForm<RegisterFormInput>({
    resolver: passwordRepeatResolver<RegisterFormInput>(registerFormSchema, 'password'),
    defaultValues: {
      fullName: '',
      email: '',
      password: '',
      passwordRepeat: '',
      // The person must tick the box themselves; `false` fails validation by design.
      acceptedTerms: false as unknown as true,
    },
  });

  const signUp = useMutation({
    mutationFn: ({ passwordRepeat: _repeat, ...input }: RegisterFormInput) =>
      registerAccount(input),
    onSuccess: (result) => {
      savePendingRegistration(result);
      navigate('/verify-email-sent', { replace: true });
    },
    onError: (error) => {
      if (!(error instanceof ApiRequestError)) return;
      if (error.code === ErrorCode.EMAIL_TAKEN) {
        form.setError('email', { message: t.register.emailTaken });
      }
      // The server repeats the same checks; show whatever it rejected next to the field.
      for (const [field, message] of Object.entries(error.fields)) {
        form.setError(field as keyof RegisterFormInput, { message });
      }
    },
  });

  const errors = form.formState.errors;
  const serverHandledInFields =
    signUp.error instanceof ApiRequestError &&
    (signUp.error.code === ErrorCode.EMAIL_TAKEN ||
      signUp.error.code === ErrorCode.VALIDATION_FAILED);

  return (
    <AuthLayout
      title={t.register.title}
      compact
      footer={
        <>
          {t.register.haveProfile} <TextLink to="/login">{t.register.login}</TextLink>
        </>
      }
    >
      {hasSocialLogin && (
        <div className="mb-3 flex flex-col gap-3.5">
          <SocialButtons />
          <Divider label={t.register.orWithEmail} />
        </div>
      )}

      <form
        noValidate
        onSubmit={form.handleSubmit((input) => signUp.mutate(input))}
        className="flex flex-col"
      >
        <div className="flex flex-col gap-0.5 lg:gap-3">
          <TextField
            label={t.register.fullName}
            autoComplete="name"
            autoCapitalize="words"
            placeholder={t.register.fullNamePlaceholder}
            error={errors.fullName?.message}
            {...form.register('fullName')}
          />
          <TextField
            label={t.register.email}
            type="email"
            inputMode="email"
            autoComplete="email"
            autoCapitalize="none"
            placeholder={t.register.emailPlaceholder}
            error={errors.email?.message}
            {...form.register('email')}
          />
          <TextField
            label={t.register.password}
            type="password"
            autoComplete="new-password"
            placeholder={t.register.passwordPlaceholder}
            error={errors.password?.message}
            {...form.register('password')}
          />
          <TextField
            label={t.register.passwordRepeat}
            type="password"
            autoComplete="new-password"
            placeholder={t.register.passwordRepeatPlaceholder}
            error={errors.passwordRepeat?.message}
            {...form.register('passwordRepeat')}
          />
        </div>

        <Checkbox
          className="mt-4"
          invalid={Boolean(errors.acceptedTerms)}
          {...form.register('acceptedTerms')}
        >
          {t.register.agreePrefix} <TextLink to="/terms">{t.register.terms}</TextLink>{' '}
          {t.register.and} <TextLink to="/privacy">{t.register.privacy}</TextLink>
        </Checkbox>
        {errors.acceptedTerms && (
          <span role="alert" className="type-caption mt-1 pl-[34px] text-danger">
            {errors.acceptedTerms.message}
          </span>
        )}

        {signUp.isError && !serverHandledInFields && (
          <div className="mt-4">
            <FormMessage kind="error">{errorMessage(signUp.error)}</FormMessage>
          </div>
        )}

        <Button type="submit" loading={signUp.isPending} className="mt-5">
          {t.register.submit}
        </Button>
      </form>
    </AuthLayout>
  );
}
