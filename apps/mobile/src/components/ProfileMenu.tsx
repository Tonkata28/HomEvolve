import { User } from 'lucide-react';
import { useNavigate } from 'react-router';
import { RoundButton } from './RoundButton';

/** Opens the signed-in profile from every existing profile entry point. */
export function ProfileButton({
  size = 'large',
}: {
  size?: 'regular' | 'large';
  align?: 'left' | 'right';
}) {
  const navigate = useNavigate();
  return (
    <RoundButton label="Моят профил" size={size} onClick={() => navigate('/profile')}>
      <User size={size === 'large' ? 26 : 22} strokeWidth={1.6} />
    </RoundButton>
  );
}
