import {
  Building2,
  Contact,
  CreditCard,
  FileText,
  HelpCircle,
  House,
  LucideIcon,
  MessageSquareText,
  MoreHorizontal,
  SlidersHorizontal,
  Store,
  UserRound,
  X,
} from 'lucide-react';
import { ReactNode, useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, useNavigate } from 'react-router';
import { chatKey, fetchConversations } from '../features/community/chat-api';
import { fetchHome, homeKey } from '../features/home/home-api';
import { t } from '../strings';

interface MoreItem {
  label: string;
  icon: LucideIcon;
  to: string;
}

/**
 * Bottom navigation of a building (Figma 714:3210) with "Още" as a speed dial: pills above
 * the button, no dimmed background; the icon turns into X. The same on every screen of the
 * building, top to bottom: Управление (for a manager, 723:7361), Помощ, Профил, Контакти,
 * Документи, Услуги; the most used one sits nearest the thumb. On a computer-sized window all of
 * this is in the menu on the left (DesktopSidebar.tsx).
 */
export function BottomNav({
  buildingId,
  active,
  onOpenChange,
}: {
  buildingId: string;
  active: 'building' | 'home' | 'finance' | 'community';
  /** Told when "Още" opens or closes; Home hides its lock button meanwhile (Figma 723:7181). */
  onOpenChange?: (open: boolean) => void;
}) {
  const [open, setOpen] = useState(false);
  useEffect(() => onOpenChange?.(open), [open, onOpenChange]);
  const navigate = useNavigate();
  const home = useQuery({ queryKey: homeKey(buildingId), queryFn: () => fetchHome(buildingId) });
  const building = `/buildings/${buildingId}`;
  const items: MoreItem[] = [
    ...(home.data?.management
      ? [{ label: t.home.manage, icon: SlidersHorizontal, to: `${building}/manage` }]
      : []),
    { label: t.home.help, icon: HelpCircle, to: `${building}/help` },
    { label: t.home.profile, icon: UserRound, to: '/profile' },
    { label: t.home.contactsMenu, icon: Contact, to: `${building}/community/contacts` },
    { label: t.documents.menu, icon: FileText, to: `${building}/documents` },
    { label: t.services.menu, icon: Store, to: `${building}/services` },
  ];
  // A dot on „Общност“ when a conversation has something unread (the list is shared with the chat tab).
  const chats = useQuery({
    queryKey: chatKey(buildingId),
    queryFn: () => fetchConversations(buildingId),
    staleTime: 30_000,
  });
  const unread = Boolean(
    chats.data?.some((c) => !c.muted && (c.unreadCount > 0 || c.manualUnread)),
  );

  // Closes on Escape, like any menu.
  useEffect(() => {
    if (!open) return;
    const close = (event: KeyboardEvent) => event.key === 'Escape' && setOpen(false);
    window.addEventListener('keydown', close);
    return () => window.removeEventListener('keydown', close);
  }, [open]);

  return (
    <>
      {open && (
        <>
          {/* Tapping anywhere outside the pills closes the menu; the screen is not dimmed. */}
          <button
            type="button"
            aria-label={t.home.moreClose}
            className="fixed inset-0 z-30 cursor-default"
            onClick={() => setOpen(false)}
          />
          <ul className="fixed lg:hidden right-[max(16px,calc((100vw-var(--app-max-width))/2+16px))] bottom-[calc(96px+env(safe-area-inset-bottom))] z-40 flex flex-col items-end gap-3">
            {items.map((item) => (
              <li key={item.label}>
                <button
                  type="button"
                  onClick={() => {
                    setOpen(false);
                    navigate(item.to);
                  }}
                  className="type-body-strong flex h-[50px] w-[172px] items-center gap-3 rounded-pill bg-surface pr-5 pl-2 text-text shadow-speed-dial"
                >
                  <span
                    className="flex size-9 items-center justify-center rounded-pill bg-action-soft text-action"
                    aria-hidden="true"
                  >
                    <item.icon size={18} strokeWidth={1.8} />
                  </span>
                  {item.label}
                </button>
              </li>
            ))}
          </ul>
        </>
      )}

      <nav
        className="fixed inset-x-0 bottom-0 z-40 mx-auto lg:hidden max-w-(--app-max-width) px-2.5 pb-[max(10px,env(safe-area-inset-bottom))]"
        aria-label={t.home.nav.home}
      >
        <div className="relative flex h-[66px] items-end justify-between rounded-xl bg-surface px-2 pb-2 shadow-bottom-bar">
          <Tab
            to={`/buildings/${buildingId}/building`}
            active={active === 'building'}
            icon={(size) => <Building2 size={size} strokeWidth={1.6} />}
            label={t.home.nav.building}
          />
          <Tab
            to={`/buildings/${buildingId}/finance`}
            active={active === 'finance'}
            icon={(size) => <CreditCard size={size} strokeWidth={1.7} />}
            label={t.home.nav.finance}
          />
          <Tab
            to={`/buildings/${buildingId}`}
            active={active === 'home'}
            icon={(size) => <House size={size} strokeWidth={1.7} />}
            label={t.home.nav.home}
          />
          <Tab
            to={`/buildings/${buildingId}/community`}
            active={active === 'community'}
            icon={(size) => <MessageSquareText size={size} strokeWidth={1.7} />}
            label={t.home.nav.community}
            dot={unread}
          />
          <button
            type="button"
            aria-expanded={open}
            aria-label={open ? t.home.moreClose : t.home.moreOpen}
            onClick={() => setOpen((value) => !value)}
            className="flex w-16 flex-col items-center text-action"
          >
            {open ? (
              <span className="-mt-3 flex size-10 items-center justify-center rounded-pill bg-action text-action-text">
                <X size={22} strokeWidth={2} />
              </span>
            ) : (
              <MoreHorizontal size={22} strokeWidth={1.8} />
            )}
            <span className="type-micro mt-1">{t.home.nav.more}</span>
          </button>
        </div>
      </nav>
    </>
  );
}

/** A working section. The current one is lifted into a circle above the bar (Figma 706:2408). */
function Tab({
  to,
  active,
  icon,
  label,
  dot = false,
}: {
  to: string;
  active: boolean;
  icon: (size: number) => ReactNode;
  label: string;
  dot?: boolean;
}) {
  return (
    <Link
      to={to}
      aria-current={active ? 'page' : undefined}
      className="flex w-16 flex-col items-center text-action"
    >
      {active ? (
        <span
          className="-mt-7 flex size-[52px] items-center justify-center rounded-pill bg-action-soft ring-4 ring-surface"
          aria-hidden="true"
        >
          {icon(24)}
        </span>
      ) : (
        <span aria-hidden="true">{icon(22)}</span>
      )}
      <span className="type-micro relative mt-1">
        {label}
        {dot && (
          <span
            className="absolute -top-6 -right-1 size-2.5 rounded-pill bg-danger ring-2 ring-surface"
            aria-hidden="true"
          />
        )}
      </span>
    </Link>
  );
}
