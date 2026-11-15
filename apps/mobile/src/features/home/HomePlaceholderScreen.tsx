import { useMutation } from '@tanstack/react-query';
import { Button } from '../../components/Button';
import { PhotoBand } from '../../components/PhotoBand';
import { signOut } from '../../lib/api-client';
import { t } from '../../strings/bg';
import { useAuth } from '../auth/auth-context';

/**
 * Temporary signed-in screen. It only proves that sign-in works end to end;
 * "Моите сгради" (Figma 745:2473) replaces it in the next step.
 */
export function HomePlaceholderScreen() {
  const auth = useAuth();
  const logout = useMutation({ mutationFn: signOut });

  if (auth.status !== 'signedIn') return null;

  return (
    <div className="app-column flex flex-col">
      <PhotoBand />
      <main className="relative flex flex-1 flex-col px-(--screen-gutter) pt-[max(96px,calc(env(safe-area-inset-top)+56px))] pb-10">
        <h1 className="type-title-1 text-text">{t.home.greeting(auth.user.fullName)}</h1>
        <p className="type-body mt-3 text-text-muted">{t.home.placeholder}</p>
        <div className="mt-auto">
          <Button variant="secondary" loading={logout.isPending} onClick={() => logout.mutate()}>
            {t.home.logout}
          </Button>
        </div>
      </main>
    </div>
  );
}
