import { useEffect, useRef, useState } from 'react';
import { Navigate, useNavigate, useSearchParams } from 'react-router';
import { AuthLayout } from '../../components/AuthLayout';
import { Button } from '../../components/Button';
import { peekReturnTo } from '../../lib/return-to';
import { t } from '../../strings';
import { verifyEmail } from './auth-api';
import { clearPendingRegistration } from './pending-registration';

/**
 * Landing page of the link in the confirmation e-mail.
 * No Figma frame exists for it yet; it is assembled from the shared sign-in elements.
 */
export function VerifyEmailLinkScreen() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const token = params.get('token');
  const [status, setStatus] = useState<'checking' | 'done' | 'invalid'>(
    token ? 'checking' : 'invalid',
  );
  // The link is single-use; guard against React running the effect twice in development.
  const started = useRef(false);

  useEffect(() => {
    if (!token || started.current) return;
    started.current = true;
    verifyEmail(token)
      .then(() => {
        clearPendingRegistration();
        setStatus('done');
      })
      .catch(() => setStatus('invalid'));
  }, [token]);

  if (status === 'done') {
    return <Navigate to={peekReturnTo() ?? '/home'} replace />;
  }

  if (status === 'checking') {
    return (
      <AuthLayout title={t.verifyLink.checking}>
        <span role="status" className="sr-only">
          {t.common.loading}
        </span>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout title={t.verifyLink.invalidTitle} description={t.verifyLink.invalidBody}>
      <Button onClick={() => navigate('/login', { replace: true })}>{t.verifyLink.toLogin}</Button>
    </AuthLayout>
  );
}
