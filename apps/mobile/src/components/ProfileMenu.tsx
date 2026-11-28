import { useQuery } from '@tanstack/react-query';
import { User } from 'lucide-react';
import { useNavigate } from 'react-router';
import { useAuth } from '../features/auth/auth-context';
import { api } from '../lib/api-client';
import { imageSrc } from '../lib/photos';
import { RoundButton } from './RoundButton';

/** Opens the signed-in profile from every existing profile entry point; shows my photo if I have one. */
export function ProfileButton({
  size = 'large',
}: {
  size?: 'regular' | 'large';
  align?: 'left' | 'right';
}) {
  const navigate = useNavigate();
  const auth = useAuth();
  // The same query (and cache) as the profile screen, so a new photo shows here at once.
  const profile = useQuery({
    queryKey: ['profile', auth.user?.id],
    queryFn: () => api<{ photoUrl: string | null }>('GET', '/profile'),
    staleTime: 60_000,
    enabled: Boolean(auth.user),
  });
  const photo = imageSrc(profile.data?.photoUrl);
  return (
    <RoundButton label="Моят профил" size={size} onClick={() => navigate('/profile')}>
      {photo ? (
        <img src={photo} alt="" className="size-full rounded-pill object-cover" />
      ) : (
        <User size={size === 'large' ? 26 : 22} strokeWidth={1.6} />
      )}
    </RoundButton>
  );
}
