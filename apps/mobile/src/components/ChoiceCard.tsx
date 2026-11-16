import { Check } from 'lucide-react';
import { ReactNode } from 'react';

interface ChoiceCardProps {
  name: string;
  selected: boolean;
  onSelect: () => void;
  title: string;
  text: string;
  icon?: ReactNode;
  /** Radio on the right (join role, 714:4038) or on the left (management mode, 741:2250). */
  radio?: 'left' | 'right';
}

/** A large radio option with a title and an explanation. */
export function ChoiceCard({ name, selected, onSelect, title, text, icon, radio = 'right' }: ChoiceCardProps) {
  const input = (
    <input
      type="radio"
      name={name}
      checked={selected}
      onChange={onSelect}
      className="size-5 shrink-0 accent-(--color-action)"
    />
  );
  return (
    <label
      className={`flex cursor-pointer items-center gap-3 rounded-lg p-4 outline -outline-offset-1 ${
        selected ? 'bg-action-soft outline-2 outline-action' : 'bg-surface outline-1 outline-border-strong'
      }`}
    >
      {radio === 'left' && input}
      {icon && (
        <span aria-hidden="true" className="text-action">
          {icon}
        </span>
      )}
      <span className="min-w-0 flex-1">
        <span className="type-title-3 block text-text">{title}</span>
        <span className="type-caption mt-0.5 block text-text-muted">{text}</span>
      </span>
      {radio === 'right' && input}
    </label>
  );
}

interface ChipProps {
  selected: boolean;
  onClick: () => void;
  children: string;
}

/** A pill that can be switched on and off (Figma 741:2308). */
export function ToggleChip({ selected, onClick, children }: ChipProps) {
  return (
    <button
      type="button"
      aria-pressed={selected}
      onClick={onClick}
      className={`type-body-strong inline-flex h-10 items-center gap-1.5 rounded-pill px-4 ${
        selected ? 'bg-action text-action-text' : 'bg-surface text-text outline-1 -outline-offset-1 outline-border-strong'
      }`}
    >
      {selected && <Check size={16} strokeWidth={2.5} aria-hidden="true" />}
      {children}
    </button>
  );
}
