import { useMutation } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { Navigate } from 'react-router';
import { AuthLayout } from '../../components/AuthLayout';
import { Button } from '../../components/Button';
import { FormMessage } from '../../components/FormMessage';
import { TextLink } from '../../components/TextLink';
import { errorMessage } from '../../lib/error-message';
import { t } from '../../strings/bg';
import { completeRegistration, resendVerification } from './auth-api';
import { clearPendingRegistration, loadPendingRegistration } from './pending-registration';

/** How often the screen asks whether the link has been opened. */
const POLL_INTERVAL_MS = 4000;

/**
 * "Confirm your e-mail" (Figma 714:3650).
 * While it is open it checks quietly whether the link was opened, on this or another device,
 * and signs the person in as soon as it was. No extra button is needed.
 */
export function VerifyEmailSentScreen() {
  const [pending] = useState(loadPendingRegistration);

  useEffect(() => {
    if (!pending) return;
    let stopped = false;

    const timer = window.setInterval(async () => {
      try {
        const done = await completeRegistration(pending.waitToken);
        if (done && !stopped) clearPendingRegistration();
      } catch {
        // A lost connection or an expired wait token: keep the screen as it is.
        // The person can still open the link or sign in normally.
      }
    }, POLL_INTERVAL_MS);

    return () => {
      stopped = true;
      window.clearInterval(timer);
    };
  }, [pending]);

  const resend = useMutation({ mutationFn: () => resendVerification(pending?.email ?? '') });

  if (!pending) {
    return <Navigate to="/login" replace />;
  }

  return (
    <AuthLayout
      title={t.verifySent.title}
      description={t.verifySent.body(pending.email)}
      footer={
        <>
          {t.verifySent.wrongEmail}{' '}
          <TextLink to="/register" onClick={clearPendingRegistration}>
            {t.verifySent.change}
          </TextLink>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        <Button variant="secondary" loading={resend.isPending} onClick={() => resend.mutate()}>
          {t.verifySent.resend}
        </Button>
        {resend.isSuccess && <FormMessage kind="success">{t.verifySent.resent}</FormMessage>}
        {resend.isError && <FormMessage kind="error">{errorMessage(resend.error)}</FormMessage>}
      </div>
    </AuthLayout>
  );
}
