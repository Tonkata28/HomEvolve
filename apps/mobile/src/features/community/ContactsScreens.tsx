import { useQuery } from '@tanstack/react-query';
import {
  ArrowLeft,
  Check,
  ChevronRight,
  Copy,
  Mail,
  MessageCircle,
  Phone,
  Search,
  UsersRound,
} from 'lucide-react';
import { ReactNode, useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { Link, useNavigate, useParams } from 'react-router';
import { Button } from '../../components/Button';
import { FormMessage } from '../../components/FormMessage';
import { PhotoBand } from '../../components/PhotoBand';
import { imageSrc } from '../../lib/photos';
import { errorMessage } from '../../lib/error-message';
import { t } from '../../strings/bg';
import { Contact, fetchContacts, initials } from './chat-api';
import { Avatar } from './ui';

/** A neighbour in a list: name, and below it only what they chose to share (CONTACTS01). */
export function ContactRow({ contact, onOpen }: { contact: Contact; onOpen: () => void }) {
  const secondary =
    contact.units[0] ??
    (contact.entrances.length ? contact.entrances.map(t.chat.entranceValue).join(', ') : '');
  return (
    <li>
      <button
        type="button"
        onClick={onOpen}
        className="flex min-h-[60px] w-full items-center gap-3 py-2 text-left"
      >
        <Avatar name={contact.fullName} photoUrl={contact.photoUrl} size={38} />
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[15px] leading-5 font-medium text-text">
            {contact.fullName}
          </span>
          <span className="block truncate text-[13px] text-text-muted">
            {secondary || t.chat.notSharedPlace}
          </span>
        </span>
        <ChevronRight size={18} className="text-action" aria-hidden="true" />
      </button>
    </li>
  );
}

/**
 * The contact card (Figma 503:4448): a full screen over the current one, with the building photo
 * at the top, the initials, quick actions and only what the person chose to share (CONTACTS01).
 * Kept under the old name, so every place that opens a contact gets the same screen.
 */
export function ContactSheet({
  buildingId,
  contact,
  onClose,
}: {
  buildingId: string;
  contact: Contact;
  onClose: () => void;
}) {
  const navigate = useNavigate();
  const [copied, setCopied] = useState<string | null>(null);
  useEffect(() => {
    const close = (event: KeyboardEvent) => event.key === 'Escape' && onClose();
    window.addEventListener('keydown', close);
    return () => window.removeEventListener('keydown', close);
  }, [onClose]);
  const write = () => {
    onClose();
    navigate(
      contact.directConversationId
        ? `/buildings/${buildingId}/chat/${contact.directConversationId}`
        : `/buildings/${buildingId}/chat/direct/${contact.userId}`,
    );
  };
  const copy = (value: string) => {
    void navigator.clipboard?.writeText(value);
    setCopied(value);
    window.setTimeout(() => setCopied(null), 1500);
  };
  const places = [
    ...contact.units,
    ...(contact.units.length ? [] : contact.entrances.map(t.chat.entranceValue)),
  ];
  const shared = Boolean(contact.phone || contact.email);

  return createPortal(
    <div
      role="dialog"
      aria-modal="true"
      aria-label={contact.fullName}
      className="fixed inset-0 z-50 overflow-y-auto bg-bg"
    >
      <div className="app-column relative flex min-h-dvh flex-col px-[18px] pt-[max(16px,calc(env(safe-area-inset-top)+8px))] pb-[max(20px,env(safe-area-inset-bottom))]">
        <PhotoBand />
        <header className="relative flex items-center">
          <button
            type="button"
            onClick={onClose}
            aria-label={t.common.back}
            className="p-2 text-action"
          >
            <ArrowLeft size={24} strokeWidth={2} aria-hidden="true" />
          </button>
          <h1 className="type-title-2 flex-1 pr-10 text-center text-text">{t.chat.contact}</h1>
        </header>

        <div className="relative mt-5 flex flex-col items-center text-center">
          {/* Big initials in a light circle with a white ring, as in the design. */}
          {imageSrc(contact.photoUrl) ? (
            <img
              src={imageSrc(contact.photoUrl)!}
              alt=""
              className="size-[104px] rounded-pill border-4 border-surface object-cover shadow-sm"
            />
          ) : (
            <span className="flex size-[104px] items-center justify-center rounded-pill border-4 border-surface bg-action-soft text-[40px] font-semibold text-action shadow-sm">
              {initials(contact.fullName)}
            </span>
          )}
          <h2 className="type-title-1 mt-4 text-text">{contact.fullName}</h2>
        </div>

        <div className="relative mt-6 flex justify-center gap-8">
          <QuickAction icon={MessageCircle} label={t.chat.messageShort} onClick={write} />
          {contact.phone && (
            <QuickAction icon={Phone} label={t.chat.call} href={`tel:${contact.phone}`} />
          )}
          {contact.email && (
            <QuickAction icon={Mail} label={t.chat.emailShort} href={`mailto:${contact.email}`} />
          )}
        </div>

        <section className="relative mt-6 rounded-xl bg-surface px-4 py-1">
          {shared ? (
            <ul className="divide-y divide-border">
              {[
                [Phone, contact.phone],
                [Mail, contact.email],
              ]
                .filter((row): row is [typeof Phone, string] => Boolean(row[1]))
                .map(([Icon, value]) => (
                  <li key={value} className="flex items-center gap-3 py-3">
                    <Icon size={20} className="shrink-0 text-action" aria-hidden="true" />
                    <span className="type-body min-w-0 flex-1 break-all text-text">{value}</span>
                    <button
                      type="button"
                      onClick={() => copy(value)}
                      aria-label={`${t.chat.copy}: ${value}`}
                      className="p-1 text-action"
                    >
                      {copied === value ? <Check size={18} /> : <Copy size={18} />}
                    </button>
                  </li>
                ))}
            </ul>
          ) : (
            <p className="type-caption py-3 text-text-muted">{t.chat.notSharedContact}</p>
          )}
        </section>

        {places.length > 0 && (
          <section className="relative mt-3 rounded-xl bg-surface p-4">
            <h3 className="type-title-3 text-text">{t.chat.unitsInBuilding}</h3>
            <ul className="mt-1">
              {places.map((place) => (
                <li key={place} className="type-body py-1 text-text">
                  {place}
                </li>
              ))}
            </ul>
          </section>
        )}

        <div className="flex-1" />
        <Button className="relative mt-6" onClick={write}>
          <MessageCircle size={20} aria-hidden="true" />
          {t.chat.writeMessage}
        </Button>
      </div>
    </div>,
    document.body,
  );
}

function QuickAction({
  icon: Icon,
  label,
  onClick,
  href,
}: {
  icon: typeof Phone;
  label: string;
  onClick?: () => void;
  href?: string;
}) {
  const inner = (
    <>
      <span className="flex size-12 items-center justify-center rounded-[16px] bg-action-soft text-action">
        <Icon size={22} aria-hidden="true" />
      </span>
      <span className="type-caption mt-1.5 text-text">{label}</span>
    </>
  );
  const className = 'flex w-20 flex-col items-center';
  return href ? (
    <a href={href} className={className}>
      {inner}
    </a>
  ) : (
    <button type="button" onClick={onClick} className={className}>
      {inner}
    </button>
  );
}

/** Small full-screen frame of the chat sub-screens: back arrow and title, no bottom bar. */
export function ChatSubLayout({
  title,
  back,
  children,
}: {
  title: string;
  back: string;
  children: ReactNode;
}) {
  return (
    <div className="app-column flex flex-col">
      <PhotoBand />
      <main className="relative flex flex-1 flex-col px-[18px] pt-[max(24px,calc(env(safe-area-inset-top)+16px))] pb-[max(24px,env(safe-area-inset-bottom))]">
        <Link to={back} className="mb-4 flex items-center gap-3 self-start text-action">
          <ArrowLeft size={22} strokeWidth={2} aria-hidden="true" />
          <h1 className="type-title-2">{title}</h1>
        </Link>
        {children}
      </main>
    </div>
  );
}

function useNeighbours(buildingId: string, query: string) {
  return useQuery({
    queryKey: ['chat', buildingId, 'contacts', query.trim().toLowerCase()],
    queryFn: () => fetchContacts(buildingId, { q: query.trim() }),
  });
}

function SearchField({
  value,
  onChange,
  placeholder,
}: {
  value: string;
  onChange: (v: string) => void;
  placeholder: string;
}) {
  return (
    <label className="flex h-[42px] items-center gap-2.5 rounded-[15px] bg-surface/80 px-3.5">
      <Search size={18} className="shrink-0 text-text-muted" aria-hidden="true" />
      <input
        type="search"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        aria-label={placeholder}
        className="type-body min-w-0 flex-1 bg-transparent text-[14px] text-text outline-none placeholder:text-text-muted"
      />
    </label>
  );
}

/** „Контакти“: neighbours of the current building, A–Z, searchable by name (CONTACTS01). */
export function ContactsScreen() {
  const { buildingId = '' } = useParams();
  const [query, setQuery] = useState('');
  const [open, setOpen] = useState<Contact | null>(null);
  const people = useNeighbours(buildingId, query);
  return (
    <ChatSubLayout title={t.chat.contacts} back={`/buildings/${buildingId}/community`}>
      <SearchField value={query} onChange={setQuery} placeholder={t.chat.searchContacts} />
      <Link
        to={`/buildings/${buildingId}/community/groups/new`}
        className="mt-3 flex items-center gap-3 rounded-lg px-1 py-2 text-action"
      >
        <span
          className="flex size-9 items-center justify-center rounded-pill bg-action-soft"
          aria-hidden="true"
        >
          <UsersRound size={18} strokeWidth={1.8} />
        </span>
        <span className="type-body-strong">{t.chat.createGroup}</span>
      </Link>
      {people.isError && <FormMessage kind="error">{errorMessage(people.error)}</FormMessage>}
      {people.data && people.data.length === 0 && (
        <p className="type-body mt-5 text-center text-text-muted">
          {query ? t.chat.noContactsFound : t.chat.noContacts}
        </p>
      )}
      <ul className="mt-1">
        {people.data?.map((contact) => (
          <ContactRow key={contact.userId} contact={contact} onOpen={() => setOpen(contact)} />
        ))}
      </ul>
      {open && (
        <ContactSheet buildingId={buildingId} contact={open} onClose={() => setOpen(null)} />
      )}
    </ChatSubLayout>
  );
}

/** „Нов разговор“: pick a neighbour (or make a group). Nothing is saved until the first message. */
export function NewConversationScreen() {
  const { buildingId = '' } = useParams();
  const navigate = useNavigate();
  const [query, setQuery] = useState('');
  const people = useNeighbours(buildingId, query);
  return (
    <ChatSubLayout title={t.chat.newConversation} back={`/buildings/${buildingId}/community`}>
      <SearchField value={query} onChange={setQuery} placeholder={t.chat.searchContacts} />
      <Link
        to={`/buildings/${buildingId}/community/groups/new`}
        className="mt-3 flex items-center gap-3 rounded-lg px-1 py-2 text-action"
      >
        <span
          className="flex size-9 items-center justify-center rounded-pill bg-action-soft"
          aria-hidden="true"
        >
          <UsersRound size={18} strokeWidth={1.8} />
        </span>
        <span className="type-body-strong">{t.chat.createGroup}</span>
      </Link>
      {people.data && people.data.length === 0 && (
        <p className="type-body mt-5 text-center text-text-muted">
          {query ? t.chat.noContactsFound : t.chat.noContacts}
        </p>
      )}
      <ul className="mt-1">
        {people.data?.map((contact) => (
          <li key={contact.userId}>
            <button
              type="button"
              onClick={() =>
                navigate(
                  contact.directConversationId
                    ? `/buildings/${buildingId}/chat/${contact.directConversationId}`
                    : `/buildings/${buildingId}/chat/direct/${contact.userId}`,
                )
              }
              className="flex min-h-[60px] w-full items-center gap-3 py-2 text-left"
            >
              <Avatar name={contact.fullName} size={38} />
              <span className="min-w-0 flex-1 truncate text-[15px] font-medium text-text">
                {contact.fullName}
              </span>
              <MessageCircle size={18} className="text-action" aria-hidden="true" />
            </button>
          </li>
        ))}
      </ul>
    </ChatSubLayout>
  );
}
