import { useQuery } from '@tanstack/react-query';
import {
  Bell,
  Building2,
  Contact,
  CreditCard,
  FileText,
  HelpCircle,
  House,
  LayoutGrid,
  LucideIcon,
  MessageSquareText,
  SlidersHorizontal,
  Store,
  UserRound,
} from 'lucide-react';
import { useLayoutEffect, useState } from 'react';
import { Link, useLocation } from 'react-router';
import { chatKey, fetchConversations } from '../features/community/chat-api';
import { fetchHome, homeKey } from '../features/home/home-api';
import { fetchNotifications, notificationsKey } from '../features/notifications/notifications-api';
import { useDesktop } from '../lib/use-desktop';
import { t } from '../strings';
import { BrandLogo } from './BrandLogo';

/** The building in the address; "new" is the wizard, not a building. */
function buildingIn(path: string): string | null {
  return /^\/buildings\/([0-9a-f-]{36})(?:\/|$)/i.exec(path)?.[1] ?? null;
}

/**
 * The menu of a computer-sized window: everything from the bottom bar and from „Още“, always open
 * on the left. On a phone it is not rendered and the bottom bar works as before.
 */
export function DesktopSidebar() {
  const { pathname } = useLocation();
  const desktop = useDesktop();
  // A video meeting uses the whole window.
  const shown = desktop && !/\/meetings\/[^/]+\/room$/.test(pathname);
  // <html data-shell> makes room for the menu and widens the screens (styles/index.css).
  useLayoutEffect(() => {
    if (!shown) return;
    document.documentElement.setAttribute('data-shell', '');
    return () => document.documentElement.removeAttribute('data-shell');
  }, [shown]);

  // On „Профил“ or „Известия“ the menu keeps showing the building one came from.
  const here = buildingIn(pathname);
  const [last, setLast] = useState(here);
  if (here && here !== last) setLast(here);
  const buildingId = here ?? (pathname === '/home' ? null : last);

  return shown ? <Sidebar buildingId={buildingId} pathname={pathname} /> : null;
}

function Sidebar({ buildingId, pathname }: { buildingId: string | null; pathname: string }) {
  const notifications = useQuery({
    queryKey: notificationsKey,
    queryFn: fetchNotifications,
    staleTime: 30_000,
  });
  return (
    <aside className="fixed inset-y-0 left-0 z-40 flex w-(--sidebar-width) flex-col overflow-y-auto border-r border-border-strong bg-surface px-4 py-6">
      <Link to="/home" aria-label={t.home.allBuildings} className="flex items-center gap-3 px-2">
        <BrandLogo size={40} className="size-10" />
        <span className="type-title-2 text-action">{t.brand}</span>
      </Link>
      <nav aria-label={t.home.mainMenu} className="mt-7 flex flex-1 flex-col">
        {buildingId && <BuildingLinks buildingId={buildingId} pathname={pathname} />}
        <ul className="mt-auto flex flex-col gap-1 pt-6">
          <Item
            to="/home"
            icon={LayoutGrid}
            label={t.buildings.title}
            active={pathname === '/home'}
          />
          <Item
            to="/notifications"
            icon={Bell}
            label={t.home.notifications}
            active={pathname.startsWith('/notifications')}
            dot={(notifications.data?.unread ?? 0) > 0}
          />
          <Item
            to="/profile"
            icon={UserRound}
            label={t.home.profile}
            active={pathname.startsWith('/profile')}
          />
        </ul>
      </nav>
    </aside>
  );
}

function BuildingLinks({ buildingId, pathname }: { buildingId: string; pathname: string }) {
  const home = useQuery({ queryKey: homeKey(buildingId), queryFn: () => fetchHome(buildingId) });
  const chats = useQuery({
    queryKey: chatKey(buildingId),
    queryFn: () => fetchConversations(buildingId),
    staleTime: 30_000,
  });
  const unread = Boolean(
    chats.data?.some((c) => !c.muted && (c.unreadCount > 0 || c.manualUnread)),
  );
  const base = `/buildings/${buildingId}`;
  const within = (part: string) => pathname.startsWith(`${base}/${part}`);
  const contacts = within('community/contacts');
  return (
    <>
      {home.data && (
        <p className="type-caption-strong mb-2 truncate px-3 text-text-muted">
          {home.data.building.name}
        </p>
      )}
      <ul className="flex flex-col gap-1">
        <Item
          to={base}
          icon={House}
          label={t.home.nav.home}
          active={pathname === base || within('access')}
        />
        <Item
          to={`${base}/building`}
          icon={Building2}
          label={t.home.nav.building}
          active={within('building')}
        />
        <Item
          to={`${base}/finance`}
          icon={CreditCard}
          label={t.home.nav.finance}
          active={within('finance')}
        />
        <Item
          to={`${base}/community`}
          icon={MessageSquareText}
          label={t.home.nav.community}
          active={(within('community') && !contacts) || within('chat')}
          dot={unread}
        />
        <Item
          to={`${base}/community/contacts`}
          icon={Contact}
          label={t.home.contactsMenu}
          active={contacts}
        />
        <Item
          to={`${base}/documents`}
          icon={FileText}
          label={t.documents.menu}
          active={within('documents')}
        />
        <Item
          to={`${base}/services`}
          icon={Store}
          label={t.services.menu}
          active={within('services')}
        />
        {home.data?.management && (
          <Item
            to={`${base}/manage`}
            icon={SlidersHorizontal}
            label={t.home.manage}
            active={within('manage')}
          />
        )}
        <Item to={`${base}/help`} icon={HelpCircle} label={t.home.help} active={within('help')} />
      </ul>
    </>
  );
}

function Item({
  to,
  icon: Icon,
  label,
  active,
  dot = false,
}: {
  to: string;
  icon: LucideIcon;
  label: string;
  active: boolean;
  dot?: boolean;
}) {
  return (
    <li>
      <Link
        to={to}
        aria-current={active ? 'page' : undefined}
        className={`type-body-strong flex h-11 items-center gap-3 rounded-md px-3 transition-colors ${
          active ? 'bg-action text-action-text' : 'text-text hover:bg-action-soft'
        }`}
      >
        <Icon
          size={20}
          strokeWidth={1.8}
          className={active ? '' : 'text-action'}
          aria-hidden="true"
        />
        <span className="flex-1">{label}</span>
        {dot && <span className="size-2.5 rounded-pill bg-danger" aria-hidden="true" />}
      </Link>
    </li>
  );
}
