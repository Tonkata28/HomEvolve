import { useMutation } from '@tanstack/react-query';
import { User } from 'lucide-react';
import { useState } from 'react';
import { useAuth } from '../features/auth/auth-context';
import { signOut } from '../lib/api-client';
import { t } from '../strings/bg';
import { Button } from './Button';
import { RoundButton } from './RoundButton';

/**
 * Profile button with a small menu (name, e-mail, "Изход").
 * Stands in for the profile screen (Figma 719:5388) until it is built.
 */
export function ProfileButton({ size = 'large', align = 'left' }: { size?: 'regular' | 'large'; align?: 'left' | 'right' }) {
  const [open, setOpen] = useState(false);
  const auth = useAuth();
  const logout = useMutation({ mutationFn: signOut });

  return (
    <div className="relative">
      <RoundButton label={t.buildings.profile} size={size} aria-expanded={open} onClick={() => setOpen((value) => !value)}>
        <User size={size === 'large' ? 26 : 22} strokeWidth={1.6} />
      </RoundButton>
      {open && auth.status === 'signedIn' && (
        <div
          className={`absolute top-full z-20 mt-2 w-64 rounded-lg bg-surface p-4 shadow-speed-dial ${align === 'left' ? 'left-0' : 'right-0'}`}
        >
          <p className="type-body-strong text-text">{auth.user.fullName}</p>
          <p className="type-caption mt-0.5 break-all text-text-muted">{auth.user.email}</p>
          <Button
            variant="secondary"
            size="regular"
            className="mt-3 bg-action-soft"
            loading={logout.isPending}
            onClick={() => logout.mutate()}
          >
            {t.buildings.logout}
          </Button>
        </div>
      )}
    </div>
  );
}
