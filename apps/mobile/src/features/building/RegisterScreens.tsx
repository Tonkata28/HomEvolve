import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ChevronRight,
  Clock,
  DoorOpen,
  Folder,
  Info,
  KeyRound,
  LucideIcon,
  Pencil,
  Phone,
  Plus,
  Search,
  ShieldCheck,
  Siren,
  Wrench,
} from 'lucide-react';
import { FormEvent, useId, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router';
import { Button } from '../../components/Button';
import { FormMessage } from '../../components/FormMessage';
import { TextField } from '../../components/TextField';
import { errorMessage } from '../../lib/error-message';
import { locale, t } from '../../strings';
import { BottomSheet } from '../community/ui';
import { BackTitle, IconTile, List, ManagerRows, Section } from './BuildingScreens';
import {
  addSupportContact,
  buildingKey,
  deleteSupportContact,
  editSupportContact,
  fetchAbout,
  fetchDevices,
  fetchHistory,
  fetchPeople,
  fetchSupportContacts,
  initials,
  SupportCategory,
  SupportContact,
  SupportContactInput,
} from './building-api';

const CATEGORY_ICON: Record<SupportCategory, LucideIcon> = {
  LIFT: Wrench,
  DOORS: DoorOpen,
  EMERGENCY: Siren,
  OTHER: Folder,
};
const CATEGORIES: SupportCategory[] = ['LIFT', 'DOORS', 'EMERGENCY', 'OTHER'];

/**
 * "Поддръжка и контакти" (Figma 643:2569): the manager, then whom to call about the lift, the
 * doors and emergencies. Everyone reads it; the manager adds, changes and removes contacts.
 */
export function SupportScreen() {
  const { buildingId = '' } = useParams();
  const about = useQuery({
    queryKey: [...buildingKey(buildingId), 'about'],
    queryFn: () => fetchAbout(buildingId),
  });
  const key = [...buildingKey(buildingId), 'support'];
  const support = useQuery({ queryKey: key, queryFn: () => fetchSupportContacts(buildingId) });
  const [editing, setEditing] = useState<SupportContact | 'new' | null>(null);
  const contacts = support.data?.contacts ?? [];
  const canEdit = Boolean(support.data?.canEdit);

  return (
    <Section buildingId={buildingId}>
      <BackTitle to={`/buildings/${buildingId}/building/about`} title={t.building.support} />
      {support.isError && <FormMessage kind="error">{errorMessage(support.error)}</FormMessage>}
      <List className="mt-3">
        {about.data && <ManagerRows buildingId={buildingId} managers={about.data.managers} />}
        {contacts.map((contact) => (
          <li key={contact.id} className="flex items-center gap-3.5 py-3">
            <IconTile icon={CATEGORY_ICON[contact.category]} />
            <div className="min-w-0 flex-1">
              <p className="type-body-strong text-text">{contact.name}</p>
              <p className="type-caption text-text-muted">
                {[t.building.supportCategory[contact.category], contact.note]
                  .filter(Boolean)
                  .join(' · ')}
              </p>
              {contact.phone && (
                <a
                  href={`tel:${contact.phone}`}
                  aria-label={t.building.call(contact.name)}
                  className="type-caption-strong mt-1 inline-flex items-center gap-1.5 text-action"
                >
                  <Phone size={14} aria-hidden="true" />
                  {contact.phone}
                </a>
              )}
            </div>
            {canEdit && (
              <button
                type="button"
                onClick={() => setEditing(contact)}
                aria-label={`${t.building.editContact}: ${contact.name}`}
                className="p-2 text-action"
              >
                <Pencil size={18} aria-hidden="true" />
              </button>
            )}
          </li>
        ))}
      </List>
      {support.data && contacts.length === 0 && (
        <EmptyState
          icon={Wrench}
          title={t.building.supportEmptyTitle}
          text={canEdit ? t.building.supportEmptyManager : t.building.supportEmpty}
        />
      )}
      {canEdit && (
        <Button
          className="mt-4"
          size="regular"
          variant="secondary"
          onClick={() => setEditing('new')}
        >
          <Plus size={18} aria-hidden="true" />
          {t.building.addContact}
        </Button>
      )}
      <Note icon={Info}>{t.building.supportDanger}</Note>
      {editing && (
        <ContactForm
          buildingId={buildingId}
          contact={editing === 'new' ? null : editing}
          onClose={() => setEditing(null)}
        />
      )}
    </Section>
  );
}

function ContactForm({
  buildingId,
  contact,
  onClose,
}: {
  buildingId: string;
  contact: SupportContact | null;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const categoryId = useId();
  const [form, setForm] = useState<SupportContactInput>({
    category: contact?.category ?? 'LIFT',
    name: contact?.name ?? '',
    note: contact?.note ?? '',
    phone: contact?.phone ?? '',
    reason: '',
  });
  const done = () => {
    void queryClient.invalidateQueries({ queryKey: [...buildingKey(buildingId), 'support'] });
    onClose();
  };
  const save = useMutation({
    mutationFn: () => {
      const body = {
        ...form,
        phone: form.phone?.trim() ? form.phone : null,
        reason: form.reason?.trim() || null,
      };
      return contact ? editSupportContact(contact.id, body) : addSupportContact(buildingId, body);
    },
    onSuccess: done,
  });
  const remove = useMutation({
    mutationFn: () => deleteSupportContact(contact!.id, form.reason),
    onSuccess: done,
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };
  const title = contact ? t.building.editContact : t.building.addContact;

  return (
    <BottomSheet label={title} onClose={onClose}>
      {/* Five fields: on a short phone, or with the keyboard open, the form scrolls. */}
      <form
        onSubmit={submit}
        className="-mx-1 flex max-h-[78dvh] flex-col gap-4 overflow-y-auto px-1"
      >
        <h2 className="type-title-3 text-text">{title}</h2>
        <div className="flex flex-col gap-2">
          <label htmlFor={categoryId} className="type-label text-text">
            {t.building.contactCategory}
          </label>
          <select
            id={categoryId}
            value={form.category}
            onChange={(e) => setForm({ ...form, category: e.target.value as SupportCategory })}
            className="type-body h-(--control-height) w-full rounded-md bg-surface px-4 text-text outline-1 -outline-offset-1 outline-border-strong focus:outline-2 focus:outline-action"
          >
            {CATEGORIES.map((category) => (
              <option key={category} value={category}>
                {t.building.supportCategory[category]}
              </option>
            ))}
          </select>
        </div>
        <TextField
          label={t.building.contactName}
          value={form.name}
          maxLength={80}
          required
          onCard
          onChange={(e) => setForm({ ...form, name: e.target.value })}
        />
        <TextField
          label={t.building.contactNote}
          placeholder={t.building.contactNotePlaceholder}
          value={form.note}
          maxLength={160}
          onCard
          onChange={(e) => setForm({ ...form, note: e.target.value })}
        />
        <TextField
          label={t.building.contactPhone}
          type="tel"
          inputMode="tel"
          value={form.phone ?? ''}
          maxLength={32}
          onCard
          onChange={(e) => setForm({ ...form, phone: e.target.value })}
        />
        <TextField
          label={t.building.reason}
          placeholder={t.building.reasonPlaceholder}
          value={form.reason ?? ''}
          maxLength={300}
          onCard
          onChange={(e) => setForm({ ...form, reason: e.target.value })}
        />
        {(save.isError || remove.isError) && (
          <FormMessage kind="error">{errorMessage(save.error ?? remove.error)}</FormMessage>
        )}
        <Button type="submit" size="regular" disabled={save.isPending}>
          {t.building.save}
        </Button>
        {contact && (
          <button
            type="button"
            onClick={() => remove.mutate()}
            disabled={remove.isPending}
            className="type-body-strong text-danger"
          >
            {t.building.deleteContact}
          </button>
        )}
      </form>
    </BottomSheet>
  );
}

/** "Собственици и обитатели" (Figma 643:4714), for the manager: everyone in the units they manage. */
export function PeopleRegisterScreen() {
  const { buildingId = '' } = useParams();
  const people = useQuery({
    queryKey: [...buildingKey(buildingId), 'people'],
    queryFn: () => fetchPeople(buildingId),
  });
  const [query, setQuery] = useState('');
  const shown = useMemo(() => {
    const all = people.data?.people ?? [];
    const words = query.trim().toLocaleLowerCase('bg-BG');
    if (!words) return all;
    return all.filter((person) => {
      const haystack = [
        person.name,
        person.unit,
        person.entrance,
        t.building.relation[person.relation],
      ]
        .join(' ')
        .toLocaleLowerCase('bg-BG');
      return words.split(/\s+/).every((word) => haystack.includes(word));
    });
  }, [people.data, query]);

  return (
    <Section buildingId={buildingId}>
      <BackTitle to={`/buildings/${buildingId}/building`} title={t.building.peopleTitleAll} />
      {people.isError && <FormMessage kind="error">{errorMessage(people.error)}</FormMessage>}
      <label className="mt-3 flex h-12 items-center gap-3 rounded-pill bg-surface px-4">
        <Search size={20} strokeWidth={1.8} className="text-text-muted" aria-hidden="true" />
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={t.building.peopleSearch}
          aria-label={t.building.peopleSearch}
          className="type-body min-w-0 flex-1 bg-transparent text-text outline-none placeholder:text-text-muted"
        />
      </label>
      {people.data && shown.length === 0 && (
        <EmptyState
          icon={Search}
          title={t.building.peopleEmpty}
          text={t.building.peopleEmptyText}
        />
      )}
      {shown.length > 0 && (
        <List className="mt-3">
          {shown.map((person) => (
            <li key={`${person.name}-${person.unitId}-${person.relation}`}>
              <Link
                to={`/buildings/${buildingId}/building/units/${person.unitId}`}
                className="flex items-center gap-3.5 py-3"
              >
                <span
                  className="type-caption-strong flex size-11 shrink-0 items-center justify-center rounded-pill bg-action-soft text-action"
                  aria-hidden="true"
                >
                  {initials(person.name)}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="type-body-strong text-text">{person.name}</p>
                  <p className="type-caption text-text-muted">
                    {t.building.personLine(
                      t.building.relation[person.relation],
                      person.unit,
                      person.entrance,
                      person.userId !== null,
                    )}
                  </p>
                </div>
                <ChevronRight
                  size={20}
                  strokeWidth={2}
                  className="shrink-0 text-action"
                  aria-hidden="true"
                />
              </Link>
            </li>
          ))}
        </List>
      )}
      <Note icon={ShieldCheck}>{t.building.peopleNote}</Note>
    </Section>
  );
}

/** "Устройства и достъп" (Figma 643:5209): the controller on each entrance I manage. */
export function DevicesScreen() {
  const { buildingId = '' } = useParams();
  const devices = useQuery({
    queryKey: [...buildingKey(buildingId), 'devices'],
    queryFn: () => fetchDevices(buildingId),
    // The online dot follows the controller's connection, so it is refreshed now and then.
    refetchInterval: 15_000,
  });
  const data = devices.data;

  return (
    <Section buildingId={buildingId}>
      <BackTitle to={`/buildings/${buildingId}/building`} title={t.building.devices} />
      {devices.isError && <FormMessage kind="error">{errorMessage(devices.error)}</FormMessage>}
      {data && (
        <List className="mt-3">
          {data.devices.map((device) => (
            <li key={device.id} className="flex items-center gap-3.5 py-3">
              <span className="relative">
                <IconTile icon={KeyRound} />
                <span
                  className={`absolute -top-0.5 -right-0.5 size-3 rounded-pill border-2 border-surface ${
                    device.online ? 'bg-success' : 'bg-border-strong'
                  }`}
                  aria-hidden="true"
                />
              </span>
              <div className="min-w-0 flex-1">
                <p className="type-body-strong text-text">
                  {t.building.entranceRow(device.entrance)} · {device.name}
                </p>
                <p className="type-caption text-text-muted">
                  {device.online ? t.building.online : t.building.offline} ·{' '}
                  {t.building.allowed(device.allowed)}
                </p>
              </div>
            </li>
          ))}
          {data.entrancesWithoutDevice.map((entrance) => (
            <li key={entrance} className="flex items-center gap-3.5 py-3">
              <IconTile icon={DoorOpen} tone="warning" />
              <div className="min-w-0 flex-1">
                <p className="type-body-strong text-text">{t.building.entranceRow(entrance)}</p>
                <p className="type-caption text-text-muted">{t.building.noDevice}</p>
              </div>
            </li>
          ))}
        </List>
      )}
      <Note icon={ShieldCheck}>{t.building.devicesNote}</Note>
    </Section>
  );
}

/** "История на промените" (Figma 431:3075), for the manager: newest first, never edited. */
export function ChangeHistoryScreen() {
  const { buildingId = '' } = useParams();
  const history = useQuery({
    queryKey: [...buildingKey(buildingId), 'history'],
    queryFn: () => fetchHistory(buildingId),
  });
  const changes = history.data?.changes ?? [];
  const when = new Intl.DateTimeFormat(locale, {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });

  return (
    <Section buildingId={buildingId}>
      <BackTitle to={`/buildings/${buildingId}/building`} title={t.building.history} />
      {history.isError && <FormMessage kind="error">{errorMessage(history.error)}</FormMessage>}
      {history.data && changes.length === 0 && (
        <EmptyState
          icon={Clock}
          title={t.building.historyEmpty}
          text={t.building.historyEmptyText}
        />
      )}
      {changes.length > 0 && (
        <List className="mt-3">
          {changes.map((change) => (
            <li key={change.id} className="flex gap-3 py-3">
              <span className="mt-1.5 size-2 shrink-0 rounded-pill bg-action" aria-hidden="true" />
              <div className="min-w-0 flex-1">
                <p className="type-caption text-text-muted">
                  {/* The server stores UTC without a zone; "Z" makes the browser show local time. */}
                  <time dateTime={change.at}>{when.format(new Date(`${change.at}Z`))}</time>
                </p>
                <p className="type-body-strong text-text">
                  {t.building.historyAction[change.action] ?? t.building.historyOther} ·{' '}
                  {change.subject}
                </p>
                <p className="type-caption text-text-muted">
                  {[change.author, change.reason].filter(Boolean).join(' · ')}
                </p>
              </div>
            </li>
          ))}
        </List>
      )}
      <Note icon={Clock}>{t.building.historyNote}</Note>
    </Section>
  );
}

/** The empty state used across the app (as in „Документи“): icon, title, one line. */
function EmptyState({
  icon: Icon,
  title,
  text,
}: {
  icon: LucideIcon;
  title: string;
  text: string;
}) {
  return (
    <div className="mt-8 flex flex-col items-center text-center">
      <span className="flex size-[72px] items-center justify-center rounded-pill bg-action-soft text-action">
        <Icon size={28} strokeWidth={1.6} aria-hidden="true" />
      </span>
      <h2 className="type-title-3 mt-4 text-text">{title}</h2>
      <p className="type-body mt-2 max-w-[280px] text-text-muted">{text}</p>
    </div>
  );
}

function Note({ icon: Icon, children }: { icon: LucideIcon; children: string }) {
  return (
    <p className="type-caption mt-4 flex items-start gap-2.5 rounded-xl bg-action-soft p-4 text-text-muted">
      <Icon size={18} className="mt-px shrink-0 text-action" aria-hidden="true" />
      {children}
    </p>
  );
}
