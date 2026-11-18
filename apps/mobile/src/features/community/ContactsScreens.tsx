import { useQuery } from '@tanstack/react-query';
import {
  ArrowLeft,
  ChevronRight,
  Mail,
  MessageCircle,
  Phone,
  Search,
  UsersRound,
  X,
} from 'lucide-react';
import { ReactNode, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { Button } from '../../components/Button';
import { FormMessage } from '../../components/FormMessage';
import { PhotoBand } from '../../components/PhotoBand';
import { errorMessage } from '../../lib/error-message';
import { t } from '../../strings/bg';
import { Contact, fetchContacts } from './chat-api';
import { Avatar, BottomSheet } from './ui';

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
        <Avatar name={contact.fullName} size={38} />
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[15px] leading-5 font-medium text-text">
            {contact.fullName}
          </span>
          {secondary && (
            <span className="block truncate text-[13px] text-text-muted">{secondary}</span>
          )}
        </span>
        <ChevronRight size={18} className="text-action" aria-hidden="true" />
      </button>
    </li>
  );
}

/** Contact card as a bottom sheet (Figma 432:1480). Fields that are not shared are left out entirely. */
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
  const place = contact.units.length
    ? contact.units.join(', ')
    : contact.entrances.map(t.chat.entranceValue).join(', ');
  return (
    <BottomSheet label={contact.fullName} onClose={onClose}>
      <div className="flex items-start gap-4">
        <Avatar name={contact.fullName} size={56} />
        <div className="min-w-0 flex-1 pt-1.5">
          <p className="type-body-strong text-text">{contact.fullName}</p>
          {place && <p className="type-caption text-text-muted">{place}</p>}
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label={t.chat.close}
          className="p-1 text-action"
        >
          <X size={22} />
        </button>
      </div>
      <Button
        className="mt-6"
        size="regular"
        onClick={() => {
          onClose();
          navigate(
            contact.directConversationId
              ? `/buildings/${buildingId}/chat/${contact.directConversationId}`
              : `/buildings/${buildingId}/chat/direct/${contact.userId}`,
          );
        }}
      >
        {t.chat.writeMessage}
      </Button>
      {(contact.phone || contact.email) && (
        <section className="mt-5">
          <h3 className="type-caption-strong text-text-muted">{t.chat.contactInfo}</h3>
          <ul className="mt-1">
            {contact.phone && (
              <li>
                <a
                  href={`tel:${contact.phone}`}
                  className="flex items-center gap-3 py-2.5 text-text"
                >
                  <Phone size={18} className="text-action" aria-hidden="true" />
                  <span className="type-body">{contact.phone}</span>
                </a>
              </li>
            )}
            {contact.email && (
              <li>
                <a
                  href={`mailto:${contact.email}`}
                  className="flex items-center gap-3 py-2.5 text-text"
                >
                  <Mail size={18} className="text-action" aria-hidden="true" />
                  <span className="type-body break-all">{contact.email}</span>
                </a>
              </li>
            )}
          </ul>
        </section>
      )}
    </BottomSheet>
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
