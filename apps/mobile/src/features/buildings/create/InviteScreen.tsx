import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowLeft } from 'lucide-react';
import { useEffect } from 'react';
import { useNavigate, useParams } from 'react-router';
import { AppLayout } from '../../../components/AppLayout';
import { BuildingPhoto } from '../../../components/BuildingPhoto';
import { Button } from '../../../components/Button';
import { FormMessage } from '../../../components/FormMessage';
import { RoundButton } from '../../../components/RoundButton';
import { Skeleton } from '../../../components/Skeleton';
import { errorMessage } from '../../../lib/error-message';
import { clearReturnTo, rememberReturnTo } from '../../../lib/return-to';
import { t } from '../../../strings';
import { useAuth } from '../../auth/auth-context';
import { overviewKey } from '../buildings-api';
import { acceptManagerInvite, getManagerInvite } from './create-api';

/**
 * Opened from the personal link a manager sends (Figma has no frame for it; built from the
 * same elements as the join screens). Signed-out visitors sign in first and come back here.
 */
export function InviteScreen() {
  const { token = '' } = useParams();
  const auth = useAuth();
  const navigate = useNavigate();

  if (auth.status !== 'signedIn') {
    return (
      <AppLayout title={t.invite.title} description={t.invite.signInFirst}>
        <Button
          size="regular"
          onClick={() => {
            rememberReturnTo(`/invite/${token}`);
            navigate('/login');
          }}
        >
          {t.invite.signIn}
        </Button>
      </AppLayout>
    );
  }
  return <SignedInInvite token={token} />;
}

function SignedInInvite({ token }: { token: string }) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  useEffect(() => clearReturnTo(), []);

  const info = useQuery({
    queryKey: ['manager-invite', token],
    queryFn: () => getManagerInvite(token),
    retry: false,
  });
  const accept = useMutation({
    mutationFn: () => acceptManagerInvite(token),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: overviewKey });
      navigate('/home', { replace: true });
    },
  });

  return (
    <AppLayout
      leading={
        <RoundButton label={t.common.back} tone="action" onClick={() => navigate('/home')}>
          <ArrowLeft size={22} strokeWidth={2} />
        </RoundButton>
      }
      title={t.invite.title}
    >
      {info.isPending && <Skeleton />}
      {info.isError && <FormMessage kind="error">{t.invite.invalid}</FormMessage>}
      {info.data && (
        <section className="rounded-xl bg-surface p-5">
          <div className="flex items-center gap-3.5">
            <BuildingPhoto url={info.data.building.photoUrl} size={64} />
            <div className="min-w-0">
              <p className="type-title-3 text-text">{info.data.building.name}</p>
              <p className="type-caption mt-0.5 text-text-muted">
                {t.buildings.address(info.data.building.address, info.data.building.city)}
              </p>
            </div>
          </div>
          <p className="type-body mt-4 text-text">
            {info.data.entrances.length > 0
              ? t.invite.text(info.data.entrances.join(', '))
              : t.invite.textWhole}
          </p>
          {accept.isError && (
            <div className="mt-4">
              <FormMessage kind="error">{errorMessage(accept.error)}</FormMessage>
            </div>
          )}
          <Button
            size="regular"
            className="mt-5"
            loading={accept.isPending}
            onClick={() => accept.mutate()}
          >
            {t.invite.accept}
          </Button>
        </section>
      )}
    </AppLayout>
  );
}
