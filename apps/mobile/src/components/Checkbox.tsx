import { Check } from 'lucide-react';
import { forwardRef, InputHTMLAttributes, ReactNode, useId } from 'react';

interface CheckboxProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'type'> {
  /** Text beside the box; may contain links. */
  children: ReactNode;
  invalid?: boolean;
}

/** 22 px checkbox with a text label (as in the Figma design). The native input stays for accessibility. */
export const Checkbox = forwardRef<HTMLInputElement, CheckboxProps>(function Checkbox(
  { children, invalid = false, className = '', ...rest },
  ref,
) {
  const id = useId();
  return (
    <div className={`flex items-start gap-3 ${className}`}>
      <span className="relative mt-0.5 size-[22px] shrink-0">
        <input
          ref={ref}
          id={id}
          type="checkbox"
          aria-invalid={invalid}
          className={`peer size-full cursor-pointer appearance-none rounded-xs border-[1.5px] bg-surface checked:border-action checked:bg-action ${
            invalid ? 'border-danger' : 'border-border-strong'
          }`}
          {...rest}
        />
        <Check
          aria-hidden="true"
          size={16}
          strokeWidth={3}
          className="pointer-events-none absolute inset-0 m-auto hidden text-action-text peer-checked:block"
        />
      </span>
      <label htmlFor={id} className="type-caption cursor-pointer pt-0.5 text-[14px] leading-[18px] text-text-muted">
        {children}
      </label>
    </div>
  );
});
