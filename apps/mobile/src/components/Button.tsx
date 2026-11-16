import { ButtonHTMLAttributes } from 'react';

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  /** primary: filled action colour. secondary: white surface with action-coloured text. */
  variant?: 'primary' | 'secondary';
  /**
   * auth: the tall pill of the sign-in screens (Figma 714:3525).
   * regular: the 52 px rounded button inside cards (Figma 714:3472, 714:4002).
   */
  size?: 'auth' | 'regular';
  /** Shows a spinner and blocks repeated presses while a request is running. */
  loading?: boolean;
}

/** The main call-to-action button. */
export function Button({
  variant = 'primary',
  size = 'auth',
  loading = false,
  disabled,
  children,
  className = '',
  ...rest
}: ButtonProps) {
  const palette =
    variant === 'primary'
      ? 'bg-action text-action-text active:brightness-90'
      : 'bg-surface text-action active:bg-action-soft';
  const shape =
    size === 'auth'
      ? 'type-button h-(--control-height-auth) rounded-pill px-6'
      : 'type-title-3 h-(--control-height) rounded-md px-5';

  return (
    <button
      type="button"
      disabled={disabled || loading}
      aria-busy={loading}
      className={`flex w-full items-center justify-center gap-2 transition-[filter,background-color,opacity] disabled:opacity-60 ${shape} ${palette} ${className}`}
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
