import { Eye, EyeOff } from 'lucide-react';
import { forwardRef, InputHTMLAttributes, useId, useState } from 'react';
import { t } from '../strings';

interface TextFieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  /** Validation message. Its presence also turns the border red. */
  error?: string;
  /** Where the message goes: beside the label (registration) or under the field (login). */
  errorPlacement?: 'label' | 'below';
  /** Marks the field as wrong without showing its own message (e.g. a shared login error). */
  invalid?: boolean;
  /** A field inside a white card needs a visible border; on the page background it needs none. */
  onCard?: boolean;
}

/**
 * Labelled input from the sign-in screens (Figma 714:3512).
 * A password field gets a show/hide button automatically.
 */
export const TextField = forwardRef<HTMLInputElement, TextFieldProps>(function TextField(
  { label, error, errorPlacement = 'label', invalid = false, onCard = false, type = 'text', className = '', ...rest },
  ref,
) {
  const id = useId();
  const errorId = `${id}-error`;
  const isPassword = type === 'password';
  const [revealed, setRevealed] = useState(false);
  const hasError = Boolean(error) || invalid;

  return (
    <div className={`flex flex-col gap-2 ${className}`}>
      <div className="flex items-baseline justify-between gap-3">
        <label htmlFor={id} className="type-label text-text">
          {label}
        </label>
        {error && errorPlacement === 'label' && (
          <span id={errorId} role="alert" className="type-caption text-right text-danger">
            {error}
          </span>
        )}
      </div>

      <div
        className={`flex h-(--control-height-auth) items-center rounded-lg bg-surface pl-4 outline-[1.5px] -outline-offset-[1.5px] ${
          // An error keeps its red ring even while the field is being corrected.
          hasError
            ? 'outline outline-danger'
            : onCard
              ? 'outline outline-border-strong focus-within:outline-action'
              : 'shadow-[var(--field-edge,0_0_#0000)] outline-transparent focus-within:outline focus-within:outline-action'
        } ${isPassword ? 'pr-1' : 'pr-4'}`}
      >
        <input
          ref={ref}
          id={id}
          type={isPassword && revealed ? 'text' : type}
          aria-invalid={hasError}
          aria-describedby={error ? errorId : undefined}
          className="type-input h-full min-w-0 flex-1 bg-transparent text-text outline-none placeholder:text-text-muted"
          {...rest}
        />
        {isPassword && (
          <button
            type="button"
            onClick={() => setRevealed((value) => !value)}
            aria-label={revealed ? t.common.hidePassword : t.common.showPassword}
            aria-pressed={revealed}
            className="flex size-11 shrink-0 items-center justify-center rounded-pill text-text-muted"
          >
            {revealed ? <EyeOff size={22} strokeWidth={1.6} /> : <Eye size={22} strokeWidth={1.6} />}
          </button>
        )}
      </div>

      {error && errorPlacement === 'below' && (
        <span id={errorId} role="alert" className="type-caption text-danger">
          {error}
        </span>
      )}
    </div>
  );
});
