import logo from '../assets/brand/logo.png';

/**
 * The HomEvolve mark, painted in the action colour through the logo as a mask.
 * In the light theme that is the logo's own blue (#0a4e81); in the dark theme it becomes
 * the lighter blue, so the mark stays visible on the dark background.
 */
export function BrandLogo({ size, className = '' }: { size: number; className?: string }) {
  return (
    <span
      aria-hidden="true"
      className={`inline-block shrink-0 bg-action ${className}`}
      style={{
        width: size,
        height: size,
        maskImage: `url(${logo})`,
        WebkitMaskImage: `url(${logo})`,
        maskSize: 'contain',
        WebkitMaskSize: 'contain',
        maskRepeat: 'no-repeat',
        WebkitMaskRepeat: 'no-repeat',
      }}
    />
  );
}
