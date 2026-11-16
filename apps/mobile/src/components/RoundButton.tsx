import { ButtonHTMLAttributes, ReactNode } from 'react';

interface RoundButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  /** Read by screen readers; the button itself only shows an icon. */
  label: string;
  /** surface: white circle (profile, add). action: filled blue circle (back in a flow). */
  tone?: 'surface' | 'action';
  size?: 'regular' | 'large';
  children: ReactNode;
}

/** Circular icon button at the top of a screen (Figma 745:2473, 714:4002). */
export function RoundButton({ label, tone = 'surface', size = 'regular', children, className = '', ...rest }: RoundButtonProps) {
  const palette = tone === 'action' ? 'bg-action text-action-text' : 'bg-surface text-text';
  const dimension = size === 'large' ? 'size-[52px]' : 'size-11';
  return (
    <button
      type="button"
      aria-label={label}
      className={`flex shrink-0 items-center justify-center rounded-pill transition-[filter] active:brightness-95 ${dimension} ${palette} ${className}`}
      {...rest}
    >
      {children}
    </button>
  );
}
