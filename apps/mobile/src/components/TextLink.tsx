import { Link, LinkProps } from 'react-router';

/** Inline link in the action colour. Inherits the size of the surrounding text. */
export function TextLink({ className = '', ...rest }: LinkProps) {
  return <Link className={`font-semibold text-action ${className}`} {...rest} />;
}
