/** Horizontal rule with a caption in the middle, e.g. "или продължи с". */
export function Divider({ label }: { label: string }) {
  return (
    <div role="separator" className="flex items-center gap-4">
      <span className="h-0.5 flex-1 bg-border-strong" />
      <span className="type-title-3 leading-5 tracking-[0.02em] text-text-muted">{label}</span>
      <span className="h-0.5 flex-1 bg-border-strong" />
    </div>
  );
}
