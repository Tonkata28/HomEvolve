import { ButtonHTMLAttributes } from 'react';

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  /** primary: filled action colour. secondary: white surface with action-coloured text. */
  variant?: 'primary' | 'secondary';
  /** Shows a spinner and blocks repeated presses while a request is running. */
  loading?: boolean;
}

/** The main call-to-action button of the sign-in screens (Figma 714:3525). */
export function Button({ variant = 'primary', loading = false, disabled, children, className = '', ...rest }: ButtonProps) {
  const palette =
    variant === 'primary'
      ? 'bg-action text-action-text active:brightness-90'
      : 'bg-surface text-action active:bg-action-soft';

  return (
    <button
      type="button"
      disabled={disabled || loading}
      aria-busy={loading}
      className={`type-button flex h-(--control-height-auth) w-full items-center justify-center gap-2 rounded-pill px-6 transition-[filter,background-color,opacity] disabled:opacity-60 ${palette} ${className}`}
      {...rest}
    >
      {loading && (
        <span
          aria-hidden="true"
          className="size-5 animate-spin rounded-pill border-2 border-current border-t-transparent"
        />
      )}
      {children}
    </button>
  );
}
