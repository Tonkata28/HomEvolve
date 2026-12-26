import photo from '../assets/brand/photo-band.jpg';

interface PhotoBandProps {
  /** The sign-in screens show the photo stronger (50%) than the rest of the app (22%). */
  strength?: 'auth' | 'default';
}

/**
 * Decorative photo behind the top of a screen.
 * It is background, not content: it scrolls away with nothing depending on it.
 * The fade is drawn ABOVE the photo and is taller than it, so no hard edge can show.
 */
export function PhotoBand({ strength = 'default' }: PhotoBandProps) {
  return (
    <div aria-hidden="true" className="photo-band pointer-events-none absolute inset-x-0 top-0 h-(--photo-band-fade-height)">
      <img
        src={photo}
        alt=""
        className="h-(--photo-band-height) w-full object-cover"
        style={{ opacity: strength === 'auth' ? 'var(--photo-band-opacity-auth)' : 'var(--photo-band-opacity)' }}
      />
      <div className="absolute inset-0" style={{ background: 'var(--photo-band-fade)' }} />
    </div>
  );
}
