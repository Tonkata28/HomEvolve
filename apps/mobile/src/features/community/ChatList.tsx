import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  BellOff,
  ChevronDown,
  ContactRound,
  EyeOff,
  LogOut,
  MailOpen,
  MessageSquarePlus,
  Pin,
  PinOff,
  Search,
  Trash2,
  X,
} from 'lucide-react';
import { KeyboardEvent, PointerEvent, useMemo, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router';
import { FormMessage } from '../../components/FormMessage';
import { Skeleton } from '../../components/Skeleton';
import { fieldErrorMessage, errorMessage } from '../../lib/error-message';
import { t } from '../../strings';
import {
  chatKey,
  clearConversation,
  Contact,
  Conversation,
  fetchContactFilters,
  fetchContacts,
  fetchConversations,
  leaveConversation,
  markRead,
  updateState,
} from './chat-api';
import { ContactRow, ContactSheet } from './ContactsScreens';
import { Avatar, ConfirmDialog, MenuItem, MenuSeparator, Popover, shortTime, useToast } from './ui';

type Filter = 'ALL' | 'GROUPS' | 'DIRECT';
type Place = { entrance?: string; floor?: number; unit?: string };

/**
 * „Разговори“ (Figma 684:1211) with the unified search (unified_search_ui_ux.md): while searching,
 * the Всички/Групи/Лични filters give way to Вход/Етаж/Апартамент, and results come in two sections.
 */
export function ChatList({
  buildingId,
  openId,
}: {
  buildingId: string;
  /** Set when the list stands beside an open conversation (ConversationScreen): which one it is. */
  openId?: string | null;
}) {
  const beside = openId !== undefined;
  const [filter, setFilter] = useState<Filter>('ALL');
  const [query, setQuery] = useState('');
  const [focused, setFocused] = useState(false);
  const [place, setPlace] = useState<Place>({});
  const [contact, setContact] = useState<Contact | null>(null);
  const list = useQuery({
    queryKey: chatKey(buildingId),
    queryFn: () => fetchConversations(buildingId),
  });
  const placeActive = Boolean(place.entrance || place.floor !== undefined || place.unit);
  const searching = focused || query.trim() !== '' || placeActive;
  const needle = query.trim().toLowerCase();

  const contacts = useQuery({
    queryKey: ['chat', buildingId, 'contacts', needle, place],
    queryFn: () => fetchContacts(buildingId, { q: needle, ...place }),
    enabled: searching && (needle.length > 0 || placeActive),
  });

  const rows = useMemo(() => list.data ?? [], [list.data]);
  const visible = useMemo(() => {
    if (searching) {
      // Searching finds hidden groups too: that is how a hidden conversation comes back.
      return needle
        ? rows.filter((r) => r.title.toLowerCase().includes(needle))
        : placeActive
          ? []
          : rows.filter((r) => !r.hidden);
    }
    return rows.filter(
      (r) =>
        !r.hidden &&
        (filter === 'ALL' || (filter === 'GROUPS' ? r.kind !== 'DIRECT' : r.kind === 'DIRECT')),
    );
  }, [rows, searching, needle, placeActive, filter]);
  // A neighbour already shown through their direct chat is not repeated under КОНТАКТИ.
  const shownPeople = new Set(visible.map((r) => r.otherUserId).filter(Boolean));
  const contactHits = (contacts.data ?? []).filter((c) => !shownPeople.has(c.userId));

  return (
    <section className="mt-4 flex flex-1 flex-col">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-[18px] leading-6 font-semibold text-action">{t.chat.conversations}</h2>
        <Link
          to={`/buildings/${buildingId}/community/contacts`}
          className="type-caption-strong flex h-9 items-center gap-1.5 rounded-[15px] bg-surface/80 px-3.5 text-[13px] text-action"
        >
          <ContactRound size={17} strokeWidth={1.8} aria-hidden="true" />
          {t.chat.contacts}
        </Link>
      </div>

      <div className="-mx-[18px] mt-3 flex flex-1 flex-col rounded-t-[24px] bg-surface/70 px-[18px] pt-4 pb-[calc(140px+env(safe-area-inset-bottom))]">
        {!searching && (
          <div className="flex justify-center gap-2" role="group">
            {(['ALL', 'GROUPS', 'DIRECT'] as const).map((value) => (
              <button
                key={value}
                type="button"
                aria-pressed={filter === value}
                onClick={() => setFilter(value)}
                className={`type-caption-strong h-[31px] rounded-[13px] px-4 text-[13px] ${
                  filter === value ? 'bg-action-soft text-action' : 'bg-surface/70 text-text-muted'
                }`}
              >
                {t.chat.filters[value]}
              </button>
            ))}
          </div>
        )}
        <label className="mt-3 flex h-[42px] items-center gap-2.5 rounded-[15px] bg-action-soft/70 px-3.5">
          <Search size={18} className="shrink-0 text-text-muted" aria-hidden="true" />
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onFocus={() => setFocused(true)}
            onBlur={() => setFocused(false)}
            placeholder={t.chat.search}
            aria-label={t.chat.search}
            className="type-body min-w-0 flex-1 bg-transparent text-[14px] text-text outline-none placeholder:text-text-muted"
          />
          {query && (
            <button
              type="button"
              aria-label={t.chat.clearSearch}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => setQuery('')}
            >
              <X size={16} className="text-text-muted" />
            </button>
          )}
        </label>
        {searching && <PlaceFilters buildingId={buildingId} value={place} onChange={setPlace} />}

        {list.isPending && <Skeleton className="mt-4" />}
        {list.isError && (
          <div className="mt-4">
            <FormMessage kind="error">{errorMessage(list.error)}</FormMessage>
          </div>
        )}

        {searching && (needle || placeActive) ? (
          <SearchResults
            buildingId={buildingId}
            conversations={visible}
            contacts={contactHits}
            loading={contacts.isFetching}
            onContact={setContact}
          />
        ) : (
          list.data && (
            <>
              {visible.length === 0 ? (
                <EmptyList filter={filter} buildingId={buildingId} />
              ) : (
                <ul className="mt-2">
                  {visible.map((row) => (
                    <ConversationRow
                      key={row.id}
                      row={row}
                      buildingId={buildingId}
                      open={row.id === openId}
                    />
                  ))}
                </ul>
              )}
            </>
          )
        )}
      </div>

      <Link
        to={`/buildings/${buildingId}/community/new`}
        aria-label={t.chat.newConversation}
        className={`${beside ? 'sticky bottom-4 ml-auto' : 'fixed right-[max(16px,calc((100vw-var(--sidebar-width)-var(--app-max-width))/2+16px))] bottom-[calc(96px+env(safe-area-inset-bottom))] lg:bottom-8'} z-30 flex size-[50px] items-center justify-center rounded-[16px] bg-action text-action-text shadow-fab`}
      >
        <MessageSquarePlus size={22} strokeWidth={1.8} />
      </Link>
      {contact && (
        <ContactSheet buildingId={buildingId} contact={contact} onClose={() => setContact(null)} />
      )}
    </section>
  );
}

function SearchResults({
  buildingId,
  conversations,
  contacts,
  loading,
  onContact,
}: {
  buildingId: string;
  conversations: Conversation[];
  contacts: Contact[];
  loading: boolean;
  onContact: (contact: Contact) => void;
}) {
  if (conversations.length === 0 && contacts.length === 0) {
    return (
      <p className="type-body mt-5 text-center text-text-muted">
        {loading ? t.common.loading : t.chat.noResults}
      </p>
    );
  }
  return (
    <div className="mt-3">
      {conversations.length > 0 && (
        <>
          <h3 className="type-micro mt-2 font-semibold tracking-wide text-text-muted">
            {t.chat.sectionConversations}
          </h3>
          <ul>
            {conversations.map((row) => (
              <ConversationRow key={row.id} row={row} buildingId={buildingId} open={false} />
            ))}
          </ul>
        </>
      )}
      {contacts.length > 0 && (
        <>
          <h3 className="type-micro mt-3 font-semibold tracking-wide text-text-muted">
            {t.chat.sectionContacts}
          </h3>
          <ul>
            {contacts.map((contact) => (
              <ContactRow
                key={contact.userId}
                contact={contact}
                onOpen={() => onContact(contact)}
              />
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

/** Вход / Етаж / Апартамент with inline panels that push the list down (only one open at a time). */
export function PlaceFilters({
  buildingId,
  value,
  onChange,
}: {
  buildingId: string;
  value: Place;
  onChange: (value: Place) => void;
}) {
  const [open, setOpen] = useState<'entrance' | 'floor' | 'unit' | null>(null);
  const [unitText, setUnitText] = useState('');
  const filters = useQuery({
    queryKey: ['chat', buildingId, 'filters'],
    queryFn: () => fetchContactFilters(buildingId),
  });
  const options = filters.data;
  const chip = (key: 'entrance' | 'floor' | 'unit', label: string, active: string | null) => (
    <button
      type="button"
      aria-expanded={open === key}
      onMouseDown={(event) => event.preventDefault()}
      onClick={() => setOpen(open === key ? null : key)}
      className={`type-caption-strong flex h-8 items-center gap-1 rounded-pill px-3 text-[13px] ${
        active ? 'bg-action text-action-text' : 'bg-surface text-action'
      }`}
    >
      {active ?? label}
      <ChevronDown size={14} className={open === key ? 'rotate-180' : ''} aria-hidden="true" />
    </button>
  );
  const values =
    open === 'entrance'
      ? options?.entrances.map((e) => ({
          label: t.chat.entranceValue(e),
          pick: () => onChange({ ...value, entrance: e }),
        }))
      : open === 'floor'
        ? options?.floors.map((f) => ({
            label: t.chat.floorValue(f),
            pick: () => onChange({ ...value, floor: f }),
          }))
        : open === 'unit'
          ? options?.units
              .filter((u) => !unitText || u.startsWith(unitText))
              .slice(0, 40)
              .map((u) => ({
                label: t.chat.apartmentValue(u),
                pick: () => onChange({ ...value, unit: u }),
              }))
          : [];
  const clearKey = {
    entrance: { ...value, entrance: undefined },
    floor: { ...value, floor: undefined },
    unit: { ...value, unit: undefined },
  };

  return (
    <div className="mt-3">
      <div className="flex flex-wrap gap-2">
        {chip(
          'entrance',
          t.chat.entrance,
          value.entrance ? t.chat.entranceValue(value.entrance) : null,
        )}
        {chip(
          'floor',
          t.chat.floor,
          value.floor !== undefined ? t.chat.floorValue(value.floor) : null,
        )}
        {chip('unit', t.chat.apartment, value.unit ? t.chat.apartmentValue(value.unit) : null)}
        {(value.entrance || value.floor !== undefined || value.unit) && (
          <button
            type="button"
            onMouseDown={(e) => e.preventDefault()}
            onClick={() => onChange({})}
            className="type-link px-1 text-[13px] text-action"
          >
            {t.chat.clearFilters}
          </button>
        )}
      </div>
      {open && (
        <div
          className="mt-2 rounded-lg bg-surface p-3"
          onMouseDown={(event) => event.preventDefault()}
        >
          {open === 'unit' && (
            <input
              value={unitText}
              onChange={(event) => setUnitText(event.target.value)}
              placeholder={t.chat.apartmentSearch}
              aria-label={t.chat.apartmentSearch}
              inputMode="numeric"
              className="type-body mb-2 h-10 w-full rounded-md bg-bg px-3 outline-none"
            />
          )}
          <div className="flex max-h-40 flex-wrap gap-2 overflow-y-auto">
            <button
              type="button"
              onClick={() => {
                onChange(clearKey[open]);
                setOpen(null);
              }}
              className="type-caption-strong h-8 rounded-pill bg-action-soft px-3 text-action"
            >
              {t.chat.anyValue}
            </button>
            {values?.map((item) => (
              <button
                key={item.label}
                type="button"
                onClick={() => {
                  item.pick();
                  setOpen(null);
                }}
                className="type-caption-strong h-8 rounded-pill bg-action-soft px-3 text-action"
              >
                {item.label}
              </button>
            ))}
          </div>
          <p className="type-micro mt-2 text-text-muted">{t.chat.filtersPrivacy}</p>
        </div>
      )}
    </div>
  );
}

function EmptyList({ filter, buildingId }: { filter: Filter; buildingId: string }) {
  if (filter === 'ALL')
    return <p className="type-body mt-5 text-center text-text-muted">{t.chat.noConversations}</p>;
  return (
    <div className="mt-6 flex flex-col items-center gap-2">
      <p className="type-body text-text-muted">
        {filter === 'DIRECT' ? t.chat.noDirect : t.chat.noGroups}
      </p>
      <Link
        to={`/buildings/${buildingId}/community/${filter === 'DIRECT' ? 'new' : 'groups/new'}`}
        className="type-link text-action"
      >
        {filter === 'DIRECT' ? t.chat.newConversation : t.chat.createGroup}
      </Link>
    </div>
  );
}

/** One conversation. Long press, right click or the menu key open its actions (CHAT04). */
function ConversationRow({
  row,
  buildingId,
  open,
}: {
  row: Conversation;
  buildingId: string;
  open: boolean;
}) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [menu, setMenu] = useState<{ x: number; y: number } | null>(null);
  const [confirm, setConfirm] = useState<'delete' | 'leave' | null>(null);
  const [toast, showToast] = useToast();
  const press = useRef<number | undefined>(undefined);
  const longPressed = useRef(false);
  const unread = row.unreadCount > 0 || row.manualUnread;

  const refresh = () => queryClient.invalidateQueries({ queryKey: chatKey(buildingId) });
  const change = useMutation({
    mutationFn: (body: Parameters<typeof updateState>[1]) => updateState(row.id, body),
    onSuccess: refresh,
    onError: (error) => showToast(fieldErrorMessage(error)),
  });
  // Real unread messages are marked read the normal way; a manual marker is just switched off.
  const read = useMutation({ mutationFn: () => markRead(row.id), onSuccess: refresh });
  const remove = useMutation({
    mutationFn: () => (confirm === 'leave' ? leaveConversation(row.id) : clearConversation(row.id)),
    onSuccess: () => {
      setConfirm(null);
      refresh();
    },
  });

  function startPress(event: PointerEvent) {
    longPressed.current = false;
    const { clientX: x, clientY: y } = event;
    press.current = window.setTimeout(() => {
      longPressed.current = true;
      setMenu({ x, y });
    }, 500);
  }
  const cancelPress = () => window.clearTimeout(press.current);
  function onKey(event: KeyboardEvent) {
    if (event.key === 'ContextMenu' || (event.shiftKey && event.key === 'F10')) {
      event.preventDefault();
      const rect = (event.currentTarget as HTMLElement).getBoundingClientRect();
      setMenu({ x: rect.right, y: rect.bottom });
    }
  }
  const act = (fn: () => void) => () => {
    setMenu(null);
    fn();
  };
  const last = row.lastMessage;
  const preview = last
    ? `${row.kind !== 'DIRECT' && !last.mine ? `${last.senderName.split(' ')[0]}: ` : last.mine ? `${t.chat.you}: ` : ''}${
        last.text ||
        (last.attachmentKind === 'IMAGE'
          ? t.chat.photo
          : last.attachmentKind === 'VIDEO'
            ? t.chat.video
            : t.chat.document)
      }`
    : row.kind === 'BUILDING'
      ? t.chat.dayStart
      : '';

  return (
    <li className={menu || open ? 'rounded-lg bg-action-soft/60' : ''}>
      <button
        type="button"
        onClick={() => !longPressed.current && navigate(`/buildings/${buildingId}/chat/${row.id}`)}
        onPointerDown={startPress}
        onPointerUp={cancelPress}
        onPointerLeave={cancelPress}
        onContextMenu={(event) => {
          event.preventDefault();
          setMenu({ x: event.clientX, y: event.clientY });
        }}
        onKeyDown={onKey}
        aria-label={`${row.title}${unread ? `, ${t.chat.unreadLabel(row.unreadCount)}` : ''}`}
        className="flex min-h-[70px] w-full items-center gap-3 py-2 text-left select-none"
      >
        <Avatar name={row.title} photoId={row.photoId} group={row.kind !== 'DIRECT'} size={38} />
        <span className="min-w-0 flex-1">
          <span
            className={`block truncate text-[15px] leading-5 text-text ${unread ? 'font-semibold' : 'font-medium'}`}
          >
            {row.title}
          </span>
          <span
            className={`block truncate text-[13px] leading-[18px] ${unread ? 'text-text' : 'text-text-muted'}`}
          >
            {preview}
          </span>
        </span>
        <span className="flex shrink-0 flex-col items-end gap-1">
          <span className="text-[11px] text-text-muted">{shortTime(row.lastActivity)}</span>
          <span className="flex items-center gap-1 text-text-muted">
            {row.muted && <BellOff size={13} aria-label={t.chat.mutedLabel} />}
            {row.pinned && <Pin size={13} aria-label={t.chat.pinnedLabel} />}
            {row.unreadCount > 0 ? (
              <span className="flex h-[18px] min-w-[18px] items-center justify-center rounded-pill bg-action px-1 text-[10px] font-semibold text-action-text">
                {row.unreadCount}
              </span>
            ) : (
              row.manualUnread && (
                <span className="size-2.5 rounded-pill bg-action" aria-hidden="true" />
              )
            )}
          </span>
        </span>
      </button>

      {menu && (
        <Popover
          anchor={menu}
          onClose={() => setMenu(null)}
          label={t.chat.menuFor(row.title)}
          align="end"
        >
          <MenuItem
            icon={row.pinned ? <PinOff size={18} /> : <Pin size={18} />}
            onClick={act(() => change.mutate({ pinned: !row.pinned }))}
          >
            {row.pinned ? t.chat.unpin : t.chat.pin}
          </MenuItem>
          <MenuItem
            icon={<MailOpen size={18} />}
            onClick={act(() =>
              !unread
                ? change.mutate({ manualUnread: true })
                : row.unreadCount > 0
                  ? read.mutate()
                  : change.mutate({ manualUnread: false }),
            )}
          >
            {unread ? t.chat.markRead : t.chat.markUnread}
          </MenuItem>
          {row.kind === 'DIRECT' && (
            <>
              <MenuSeparator />
              <MenuItem
                danger
                icon={<Trash2 size={18} />}
                onClick={act(() => setConfirm('delete'))}
              >
                {t.chat.delete}
              </MenuItem>
            </>
          )}
          {row.kind === 'GROUP' && (
            <>
              <MenuSeparator />
              <MenuItem
                icon={<EyeOff size={18} />}
                onClick={act(() =>
                  change.mutate(
                    { hidden: true },
                    { onSuccess: () => showToast(t.chat.hiddenToast) },
                  ),
                )}
              >
                {t.chat.hide}
              </MenuItem>
              <MenuItem danger icon={<LogOut size={18} />} onClick={act(() => setConfirm('leave'))}>
                {t.chat.leave}
              </MenuItem>
            </>
          )}
        </Popover>
      )}
      {confirm && (
        <ConfirmDialog
          title={confirm === 'leave' ? t.chat.leaveTitle : t.chat.deleteTitle}
          text={confirm === 'leave' ? t.chat.leaveText : t.chat.deleteText}
          confirm={confirm === 'leave' ? t.chat.leave : t.chat.delete}
          busy={remove.isPending}
          onConfirm={() => remove.mutate()}
          onCancel={() => setConfirm(null)}
        />
      )}
      {toast}
    </li>
  );
}
