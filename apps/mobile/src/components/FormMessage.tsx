interface FormMessageProps {
  kind: 'error' | 'success';
  children: string;
}

/** A message about the whole form (network failure, rate limit, confirmation). */
export function FormMessage({ kind, children }: FormMessageProps) {
  const palette = kind === 'error' ? 'bg-danger-bg text-danger' : 'bg-success-bg text-success';
  return (
    <p role={kind === 'error' ? 'alert' : 'status'} className={`type-body rounded-md px-4 py-3 ${palette}`}>
      {children}
    </p>
  );
}
