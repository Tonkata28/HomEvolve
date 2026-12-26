import { Users } from 'lucide-react';
import { ReactNode, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { locale, t } from '../../strings';
import { imageSrc } from '../../lib/photos';
import { attachmentUrl, initials } from './chat-api';

/** Round avatar: the group photo if there is one, else initials, else a people icon (CHAT 6.6). */
export function Avatar({
  name,
  photoId,
  photoUrl,
  group = false,
  size = 40,
}: {
  name: string;
  photoId?: string | null;
  /** A profile photo ("/images/…"), shown instead of the initials. */
  photoUrl?: string | null;
  group?: boolean;
  size?: number;
}) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    if (photoId)
      attachmentUrl(photoId)
        .then((url) => alive && setSrc(url))
        .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [photoId]);
  const style = { width: size, height: size };
  const profile = imageSrc(photoUrl);
  if (profile)
    return (
      <img src={profile} alt="" style={style} className="shrink-0 rounded-pill object-cover" />
    );
  if (src)
    return <img src={src} alt="" style={style} className="shrink-0 rounded-pill object-cover" />;
  return (
    <span
      // The initials grow with the circle: tiny letters in a large avatar look lost.
      style={{ ...style, fontSize: size >= 56 ? Math.round(size * 0.36) : undefined }}
      aria-hidden="true"
      className="type-caption-strong flex shrink-0 items-center justify-center rounded-pill bg-action-soft text-action"
    >
      {group ? <Users size={Math.round(size * 0.5)} strokeWidth={1.7} /> : initials(name)}
    </span>
  );
}

/** A small white menu near what opened it; closes on outside tap or Escape (one open at a time). */
export function Popover({
  anchor,
  onClose,
  label,
  align = 'start',
  children,
}: {
  anchor: { x: number; y: number };
  onClose: () => void;
  label: string;
  /** 'end': `anchor.x` is the right edge of the button and the menu lines up with it. */
  align?: 'start' | 'end';
  children: ReactNode;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [position, setPosition] = useState(anchor);
  useEffect(() => {
    const element = box.current;
    if (!element) return;
    // Keep the menu inside the app's column (on a wide screen the app is a centred column, not
    // the whole window), and measure again whenever its content changes size.
    const place = () => {
      const rect = element.getBoundingClientRect();
      const column = document.querySelector('.app-column')?.getBoundingClientRect();
      const left = Math.max(column?.left ?? 0, 0) + 12;
      const right = Math.min(column?.right ?? window.innerWidth, window.innerWidth) - 12;
      const wanted = align === 'end' ? anchor.x - rect.width : anchor.x;
      const x = Math.max(left, Math.min(wanted, right - rect.width));
      const y = Math.max(12, Math.min(anchor.y, window.innerHeight - rect.height - 12));
      setPosition({ x, y });
    };
    place();
    const observer = new ResizeObserver(place);
    observer.observe(element);
    return () => observer.disconnect();
  }, [anchor, align]);
  useEffect(() => {
    const close = (event: KeyboardEvent) => event.key === 'Escape' && onClose();
    window.addEventListener('keydown', close);
    box.current?.querySelector<HTMLElement>('[role="menuitem"]')?.focus();
    return () => window.removeEventListener('keydown', close);
  }, [onClose]);
  return createPortal(
    <>
      <button
        type="button"
        aria-label={t.chat.close}
        className="fixed inset-0 z-50 cursor-default"
        onClick={onClose}
      />
      <div
        ref={box}
        role="menu"
        aria-label={label}
        style={{ left: position.x, top: position.y }}
        className="fixed z-50 max-w-[calc(100vw-24px)] min-w-[220px] rounded-[14px] bg-surface py-1.5 shadow-speed-dial"
      >
        {children}
      </div>
    </>,
    document.body,
  );
}

export function MenuItem({
  icon,
  children,
  onClick,
  danger = false,
  trailing,
}: {
  icon: ReactNode;
  children: ReactNode;
  onClick: () => void;
  danger?: boolean;
  trailing?: ReactNode;
}) {
  return (
    <button
      type="button"
      role="menuitem"
      onClick={onClick}
      className={`type-caption-strong flex min-h-11 w-full items-center gap-3 px-4 text-left text-[14px] focus:bg-action-soft focus:outline-none ${
        danger ? 'text-danger' : 'text-text'
      }`}
    >
      <span aria-hidden="true" className={danger ? 'text-danger' : 'text-text'}>
        {icon}
      </span>
      <span className="flex-1">{children}</span>
      {trailing}
    </button>
  );
}

export function MenuSeparator() {
  return <div className="mx-4 my-1 border-t border-border" role="separator" />;
}

/** A centred confirmation for destructive actions (delete, leave). */
export function ConfirmDialog({
  title,
  text,
  confirm,
  onConfirm,
  onCancel,
  busy = false,
}: {
  title: string;
  text: string;
  confirm: string;
  onConfirm: () => void;
  onCancel: () => void;
  busy?: boolean;
}) {
  useEffect(() => {
    const close = (event: KeyboardEvent) => event.key === 'Escape' && onCancel();
    window.addEventListener('keydown', close);
    return () => window.removeEventListener('keydown', close);
  }, [onCancel]);
  return createPortal(
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-scrim px-6">
      <div
        role="alertdialog"
        aria-modal="true"
        aria-label={title}
        className="w-full max-w-[340px] rounded-xl bg-surface p-5"
      >
        <h2 className="type-title-3 text-text">{title}</h2>
        <p className="type-body mt-2 text-text-muted">{text}</p>
        <div className="mt-5 flex justify-end gap-2">
          <button
            type="button"
            autoFocus
            onClick={onCancel}
            className="type-body-strong h-10 rounded-pill px-4 text-action"
          >
            {t.chat.cancel}
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={onConfirm}
            className="type-body-strong h-10 rounded-pill bg-danger-bg px-4 text-danger disabled:opacity-60"
          >
            {confirm}
          </button>
        </div>
      </div>
    </div>,
    document.body,
  );
}

/** Modal panel from the bottom (contact card, attachments). Closes on X, outside tap or Escape. */
export function BottomSheet({
  label,
  onClose,
  children,
}: {
  label: string;
  onClose: () => void;
  children: ReactNode;
}) {
  useEffect(() => {
    const close = (event: KeyboardEvent) => event.key === 'Escape' && onClose();
    window.addEventListener('keydown', close);
    return () => window.removeEventListener('keydown', close);
  }, [onClose]);
  return createPortal(
    <div className="fixed inset-0 z-50 flex items-end justify-center lg:items-center lg:pl-(--sidebar-width)">
      <button
        type="button"
        aria-label={t.chat.close}
        className="absolute inset-0 bg-scrim"
        onClick={onClose}
      />
      <div
        role="dialog"
        aria-modal="true"
        aria-label={label}
        className="relative w-full max-w-[480px] rounded-t-[24px] bg-surface px-6 pt-3 lg:rounded-[24px] pb-[max(24px,env(safe-area-inset-bottom))]"
      >
        <span
          className="mx-auto mb-3 block h-1 w-10 rounded-pill lg:invisible bg-border-strong"
          aria-hidden="true"
        />
        {children}
      </div>
    </div>,
    document.body,
  );
}

/** A short message at the bottom that goes away by itself. */
export function useToast(): [ReactNode, (text: string) => void] {
  const [text, setText] = useState<string | null>(null);
  useEffect(() => {
    if (!text) return;
    const timer = window.setTimeout(() => setText(null), 2600);
    return () => window.clearTimeout(timer);
  }, [text]);
  const node = text
    ? createPortal(
        <div
          role="status"
          className="type-caption-strong fixed bottom-[calc(110px+env(safe-area-inset-bottom))] left-1/2 z-50 max-w-[90vw] -translate-x-1/2 rounded-pill bg-text px-4 py-2.5 text-surface"
        >
          {text}
        </div>,
        document.body,
      )
    : null;
  return [node, setText];
}

/** "18:42" today, "Вчера", or "12.11" for older dates. */
export function shortTime(iso: string): string {
  const date = new Date(iso);
  const now = new Date();
  if (date.toDateString() === now.toDateString()) {
    return date.toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' });
  }
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  if (date.toDateString() === yesterday.toDateString()) return t.chat.yesterday;
  return date.toLocaleDateString(locale, { day: '2-digit', month: '2-digit' });
}

/**
 * Asks for a short text in the app's own sheet (instead of the browser's grey prompt box):
 * a note on a signal, the reason for a reversal, what is wrong with an expense.
 */
export function PromptSheet({
  title,
  placeholder,
  confirm,
  minLength = 2,
  onSubmit,
  onClose,
}: {
  title: string;
  placeholder?: string;
  confirm: string;
  minLength?: number;
  onSubmit: (text: string) => void;
  onClose: () => void;
}) {
  const [text, setText] = useState('');
  const ready = text.trim().length >= minLength;
  return (
    <BottomSheet label={title} onClose={onClose}>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          if (ready) {
            onSubmit(text.trim());
            onClose();
          }
        }}
      >
        <h2 className="type-title-3 text-text">{title}</h2>
        <textarea
          autoFocus
          rows={3}
          maxLength={500}
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder={placeholder}
          aria-label={title}
          className="type-body mt-3 w-full resize-none rounded-md bg-surface p-3 text-text outline-1 -outline-offset-1 outline-border-strong placeholder:text-text-muted focus:outline-2 focus:outline-action"
        />
        <div className="mt-4 grid grid-cols-2 gap-3">
          <button
            type="button"
            onClick={onClose}
            className="type-body-strong h-11 rounded-pill bg-action-soft text-action"
          >
            {t.chat.cancel}
          </button>
          <button
            type="submit"
            disabled={!ready}
            className="type-body-strong h-11 rounded-pill bg-action text-action-text disabled:opacity-50"
          >
            {confirm}
          </button>
        </div>
      </form>
    </BottomSheet>
  );
}
