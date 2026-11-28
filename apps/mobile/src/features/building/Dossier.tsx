import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Building2, CalendarOff, Dog, Pencil, Plus, Trash2, UserRound } from 'lucide-react';
import { FormEvent, ReactNode, useId, useState } from 'react';
import { useParams } from 'react-router';
import { Button } from '../../components/Button';
import { FormMessage } from '../../components/FormMessage';
import { TextField } from '../../components/TextField';
import { errorMessage, fieldErrorMessage } from '../../lib/error-message';
import { locale, t } from '../../strings';
import { BottomSheet } from '../community/ui';
import { BackTitle, Chip, Section } from './BuildingScreens';
import {
  addAbsence,
  addCompany,
  addAnimal,
  addHousehold,
  AnimalKind,
  Dossier,
  dossierKey,
  DossierPerson,
  editPerson,
  fetchDossier,
  monthText,
  removeAbsence,
  removeAnimal,
  removePerson,
  setRepresentative,
  setUsage,
  UnitUsage,
} from './building-api';

/**
 * „Досие на обекта“: the rest of the house book for one unit (ЗУЕС чл. 7, ал. 2, т. 4-7 и ал. 6).
 * The people of the unit, its manager and the controller see it; the manager and the owners change it.
 * Every change goes into „История на промените“ with its author.
 */

const USAGES: UnitUsage[] = ['LIVED_IN', 'EMPTY', 'SHORT_STAY', 'BUSINESS'];
const KINDS: AnimalKind[] = ['DOG', 'CAT', 'OTHER'];
const SELECT =
  'type-body h-(--control-height) w-full rounded-md bg-surface px-4 text-text outline-1 -outline-offset-1 outline-border-strong focus:outline-2 focus:outline-action';
const thisMonth = () => new Date().toISOString().slice(0, 7);
const count = (n: number) => n.toLocaleString(locale, { maximumFractionDigits: 1 });

type Sheet =
  | { kind: 'usage' }
  | { kind: 'addPerson' }
  | { kind: 'person'; person: DossierPerson }
  | { kind: 'absence' }
  | { kind: 'animal' }
  | { kind: 'addCompany' }
  | { kind: 'company'; person: DossierPerson };

export function DossierScreen() {
  const { buildingId = '', unitId = '' } = useParams();
  const dossier = useQuery({ queryKey: dossierKey(unitId), queryFn: () => fetchDossier(unitId) });
  const [sheet, setSheet] = useState<Sheet | null>(null);
  const data = dossier.data;
  const close = () => setSheet(null);

  return (
    <Section buildingId={buildingId}>
      <BackTitle to={`/buildings/${buildingId}/building/units/${unitId}`} title={t.dossier.title} />
      {dossier.isError && <FormMessage kind="error">{errorMessage(dossier.error)}</FormMessage>}
      {data && (
        <>
          <p className="type-caption mt-2 text-text-muted">{t.dossier.hint}</p>
          {data.people.some((p) => p.kind !== 'COMPANY' && !p.birthMonth) && (
            <p className="type-caption mt-3 rounded-xl bg-warning-bg p-3 text-text" role="status">
              {t.dossier.missingData}
            </p>
          )}

          <Card
            title={t.dossier.usageTitle}
            action={data.canEdit ? () => setSheet({ kind: 'usage' }) : undefined}
            actionLabel={t.dossier.edit}
            actionIcon={Pencil}
          >
            <p className="type-body-strong text-text">
              {t.dossier.usage[data.usage]}
              {data.usageMultiplier != null && ` ${t.dossier.timesValue(data.usageMultiplier)}`}
            </p>
            <p className="type-caption mt-1 text-text-muted">{t.dossier.usageHelp[data.usage]}</p>
            <p className="type-caption mt-2 text-text">
              {t.dossier.counted(count(data.countedPeople), count(data.countedWithAnimals))}
            </p>
            {data.agreements && (
              <p className="type-caption mt-2 border-t border-border pt-2 text-text-muted">
                {t.dossier.agreements}: {data.agreements}
              </p>
            )}
          </Card>

          <Card
            title={t.dossier.people}
            action={data.canEdit ? () => setSheet({ kind: 'addPerson' }) : undefined}
            actionLabel={t.dossier.addPerson}
            actionIcon={Plus}
          >
            <ul className="flex flex-col divide-y divide-border">
              {data.people.map((p) =>
                p.kind === 'COMPANY' ? (
                  <li key={p.id}>
                    <button
                      type="button"
                      disabled={!data.canManage}
                      onClick={() => setSheet({ kind: 'company', person: p })}
                      className="flex w-full items-center gap-3 py-2.5 text-left disabled:cursor-default"
                    >
                      <Building2 size={20} className="shrink-0 text-action" aria-hidden="true" />
                      <span className="min-w-0 flex-1">
                        <span className="type-body-strong block text-text">{p.name}</span>
                        <span className="type-caption block text-text-muted">
                          {t.dossier.company} · {p.eik && t.dossier.eikValue(p.eik)} ·{' '}
                          {p.representative
                            ? t.dossier.through(p.representative)
                            : t.dossier.noRepresentative}
                        </span>
                      </span>
                    </button>
                  </li>
                ) : (
                  <li key={p.id}>
                    <button
                      type="button"
                      disabled={!data.canEdit}
                      onClick={() => setSheet({ kind: 'person', person: p })}
                      className="flex w-full items-center gap-3 py-2.5 text-left disabled:cursor-default"
                    >
                      <UserRound size={20} className="shrink-0 text-action" aria-hidden="true" />
                      <span className="min-w-0 flex-1">
                        <span className="type-body-strong block text-text">
                          {p.me ? `${p.name} (${t.building.you})` : p.name}
                        </span>
                        <span className="type-caption block text-text-muted">
                          {t.dossier.relation[p.relation]}
                          {p.birthMonth && ` · ${t.dossier.born(monthText(p.birthMonth))}`}
                        </span>
                      </span>
                      {p.underSix && <Chip tone="success">{t.dossier.underSix}</Chip>}
                      {!p.livesHere && <Chip tone="warning">{t.dossier.notLiving}</Chip>}
                      {!p.birthMonth && !p.underSix && p.livesHere && (
                        <Chip tone="warning">{t.dossier.noAge}</Chip>
                      )}
                    </button>
                  </li>
                ),
              )}
            </ul>
            {data.canManage && (
              <button
                type="button"
                onClick={() => setSheet({ kind: 'addCompany' })}
                className="type-caption-strong mt-2 inline-flex items-center gap-1.5 text-action"
              >
                <Building2 size={16} aria-hidden="true" />
                {t.dossier.addCompany}
              </button>
            )}
          </Card>

          <Card
            title={t.dossier.absences}
            hint={t.dossier.absencesHint}
            action={data.canEdit ? () => setSheet({ kind: 'absence' }) : undefined}
            actionLabel={t.dossier.addAbsence}
            actionIcon={Plus}
          >
            {data.absences.length === 0 ? (
              <p className="type-caption text-text-muted">{t.dossier.empty}</p>
            ) : (
              <ul className="flex flex-col divide-y divide-border">
                {data.absences.map((a) => (
                  <ItemRow
                    key={a.id}
                    icon={CalendarOff}
                    title={a.person}
                    text={t.dossier.absenceRange(monthText(a.fromMonth), monthText(a.toMonth))}
                    onRemove={data.canEdit ? () => removeAbsence(unitId, a.id) : undefined}
                    unitId={unitId}
                  />
                ))}
              </ul>
            )}
          </Card>

          <Card
            title={t.dossier.animals}
            hint={t.dossier.animalsHint}
            action={data.canEdit ? () => setSheet({ kind: 'animal' }) : undefined}
            actionLabel={t.dossier.addAnimal}
            actionIcon={Plus}
          >
            {data.animals.length === 0 ? (
              <p className="type-caption text-text-muted">{t.dossier.empty}</p>
            ) : (
              <ul className="flex flex-col divide-y divide-border">
                {data.animals.map((a) => (
                  <ItemRow
                    key={a.id}
                    icon={Dog}
                    title={
                      a.name
                        ? `${t.dossier.animalKind[a.kind]} · ${a.name}`
                        : t.dossier.animalKind[a.kind]
                    }
                    text={a.passport ? t.dossier.passportValue(a.passport) : undefined}
                    onRemove={data.canEdit ? () => removeAnimal(unitId, a.id) : undefined}
                    unitId={unitId}
                  />
                ))}
              </ul>
            )}
          </Card>
        </>
      )}
      {data && sheet?.kind === 'usage' && <UsageSheet data={data} onClose={close} />}
      {sheet?.kind === 'addPerson' && <AddPersonSheet unitId={unitId} onClose={close} />}
      {sheet?.kind === 'person' && (
        <PersonSheet unitId={unitId} person={sheet.person} onClose={close} />
      )}
      {data && sheet?.kind === 'absence' && <AbsenceSheet data={data} onClose={close} />}
      {sheet?.kind === 'animal' && <AnimalSheet unitId={unitId} onClose={close} />}
      {sheet?.kind === 'addCompany' && <AddCompanySheet unitId={unitId} onClose={close} />}
      {sheet?.kind === 'company' && (
        <RepresentativeSheet unitId={unitId} company={sheet.person} onClose={close} />
      )}
    </Section>
  );
}

function Card({
  title,
  hint,
  action,
  actionLabel,
  actionIcon: Icon,
  children,
}: {
  title: string;
  hint?: string;
  action?: () => void;
  actionLabel: string;
  actionIcon: typeof Plus;
  children: ReactNode;
}) {
  return (
    <section className="mt-3 rounded-xl bg-surface p-4">
      <div className="flex items-center justify-between gap-3">
        <h2 className="type-title-3 text-text">{title}</h2>
        {action && (
          <button
            type="button"
            onClick={action}
            className="type-caption-strong inline-flex items-center gap-1.5 text-action"
          >
            <Icon size={16} aria-hidden="true" />
            {actionLabel}
          </button>
        )}
      </div>
      {hint && <p className="type-caption mt-1 text-text-muted">{hint}</p>}
      <div className="mt-3">{children}</div>
    </section>
  );
}

function ItemRow({
  icon: Icon,
  title,
  text,
  onRemove,
  unitId,
}: {
  icon: typeof Plus;
  title: string;
  text?: string;
  onRemove?: () => Promise<Dossier>;
  unitId: string;
}) {
  const remove = useSave(unitId, () => onRemove!());
  return (
    <li className="flex items-center gap-3 py-2.5">
      <Icon size={20} className="shrink-0 text-action" aria-hidden="true" />
      <span className="min-w-0 flex-1">
        <span className="type-body-strong block text-text">{title}</span>
        {text && <span className="type-caption block text-text-muted">{text}</span>}
      </span>
      {onRemove && (
        <button
          type="button"
          aria-label={t.dossier.remove}
          disabled={remove.isPending}
          onClick={() => remove.mutate()}
          className="flex size-9 items-center justify-center rounded-pill text-text-muted hover:bg-surface-muted"
        >
          <Trash2 size={18} aria-hidden="true" />
        </button>
      )}
    </li>
  );
}

/** Saves, puts the new dossier in the cache, and refreshes the unit and the history. */
function useSave(unitId: string, run: () => Promise<Dossier>, onDone?: () => void) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: (result) => {
      queryClient.setQueryData(dossierKey(unitId), result);
      void queryClient.invalidateQueries({ queryKey: ['unit', unitId] });
      void queryClient.invalidateQueries({ queryKey: ['building'] });
      onDone?.();
    },
  });
}

function SheetForm({
  title,
  onClose,
  onSubmit,
  error,
  pending,
  children,
}: {
  title: string;
  onClose: () => void;
  onSubmit: () => void;
  error: unknown;
  pending: boolean;
  children: ReactNode;
}) {
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSubmit();
  };
  return (
    <BottomSheet label={title} onClose={onClose}>
      <form
        onSubmit={submit}
        className="-mx-1 flex max-h-[78dvh] flex-col gap-4 overflow-y-auto px-1"
      >
        <h2 className="type-title-3 text-text">{title}</h2>
        {children}
        {error != null && <FormMessage kind="error">{fieldErrorMessage(error)}</FormMessage>}
        <Button type="submit" size="regular" loading={pending}>
          {t.dossier.save}
        </Button>
      </form>
    </BottomSheet>
  );
}

function Select({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: { value: string; label: string }[];
}) {
  const id = useId();
  return (
    <div className="flex flex-col gap-2">
      <label htmlFor={id} className="type-label text-text">
        {label}
      </label>
      <select id={id} value={value} onChange={(e) => onChange(e.target.value)} className={SELECT}>
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </div>
  );
}

function ReasonField({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  return (
    <TextField
      label={t.building.reason}
      placeholder={t.building.reasonPlaceholder}
      value={value}
      maxLength={300}
      onCard
      onChange={(e) => onChange(e.target.value)}
    />
  );
}

function UsageSheet({ data, onClose }: { data: Dossier; onClose: () => void }) {
  const [usage, setUsageValue] = useState<UnitUsage>(data.usage);
  const [times, setTimes] = useState(String(data.usageMultiplier ?? 3));
  const [agreements, setAgreements] = useState(data.agreements ?? '');
  const [reason, setReason] = useState('');
  const save = useSave(
    data.unitId,
    () =>
      setUsage(data.unitId, {
        usage,
        usageMultiplier: usage === 'BUSINESS' ? Number(times) : null,
        agreements: agreements.trim() || null,
        reason: reason.trim() || null,
      }),
    onClose,
  );
  return (
    <SheetForm
      title={t.dossier.usageTitle}
      onClose={onClose}
      onSubmit={() => save.mutate()}
      error={save.error}
      pending={save.isPending}
    >
      <Select
        label={t.dossier.usageTitle}
        value={usage}
        onChange={(v) => setUsageValue(v as UnitUsage)}
        options={USAGES.map((u) => ({ value: u, label: t.dossier.usage[u] }))}
      />
      <p className="type-caption -mt-2 text-text-muted">{t.dossier.usageHelp[usage]}</p>
      {usage === 'BUSINESS' && (
        <Select
          label={t.dossier.multiplier}
          value={times}
          onChange={setTimes}
          options={['3', '4', '5'].map((n) => ({
            value: n,
            label: t.dossier.timesValue(Number(n)),
          }))}
        />
      )}
      <TextField
        label={t.dossier.agreements}
        placeholder={t.dossier.agreementsPlaceholder}
        value={agreements}
        maxLength={1000}
        onCard
        onChange={(e) => setAgreements(e.target.value)}
      />
      <ReasonField value={reason} onChange={setReason} />
    </SheetForm>
  );
}

function AddPersonSheet({ unitId, onClose }: { unitId: string; onClose: () => void }) {
  const [name, setName] = useState('');
  const [born, setBorn] = useState('');
  const [relation, setRelation] = useState<'RESIDENT' | 'TENANT'>('RESIDENT');
  const [reason, setReason] = useState('');
  const save = useSave(
    unitId,
    () =>
      addHousehold(unitId, {
        fullName: name.trim(),
        birthMonth: born,
        relation,
        reason: reason.trim() || null,
      }),
    onClose,
  );
  return (
    <SheetForm
      title={t.dossier.addPerson}
      onClose={onClose}
      onSubmit={() => save.mutate()}
      error={save.error}
      pending={save.isPending}
    >
      <TextField
        label={t.dossier.fullName}
        value={name}
        required
        maxLength={120}
        onCard
        onChange={(e) => setName(e.target.value)}
      />
      <TextField
        label={t.dossier.birthMonth}
        type="month"
        value={born}
        required
        max={thisMonth()}
        onCard
        onChange={(e) => setBorn(e.target.value)}
      />
      <p className="type-caption -mt-2 text-text-muted">{t.dossier.birthHint}</p>
      <Select
        label={t.dossier.person}
        value={relation}
        onChange={(v) => setRelation(v as 'RESIDENT' | 'TENANT')}
        options={(['RESIDENT', 'TENANT'] as const).map((r) => ({
          value: r,
          label: t.dossier.relation[r],
        }))}
      />
      <ReasonField value={reason} onChange={setReason} />
    </SheetForm>
  );
}

function PersonSheet({
  unitId,
  person,
  onClose,
}: {
  unitId: string;
  person: DossierPerson;
  onClose: () => void;
}) {
  const [born, setBorn] = useState(person.birthMonth ?? '');
  const [livesHere, setLivesHere] = useState(person.livesHere);
  const [reason, setReason] = useState('');
  const owner = person.relation === 'OWNER';
  const save = useSave(
    unitId,
    () =>
      editPerson(unitId, person.id, {
        birthMonth: born || null,
        livesHere: owner ? livesHere : null,
        reason: reason.trim() || null,
      }),
    onClose,
  );
  const remove = useSave(unitId, () => removePerson(unitId, person.id), onClose);
  return (
    <SheetForm
      title={person.name}
      onClose={onClose}
      onSubmit={() => save.mutate()}
      error={save.error ?? remove.error}
      pending={save.isPending}
    >
      <p className="type-caption -mt-2 text-text-muted">{t.dossier.relation[person.relation]}</p>
      <TextField
        label={t.dossier.birthMonth}
        type="month"
        value={born}
        max={thisMonth()}
        onCard
        onChange={(e) => setBorn(e.target.value)}
      />
      <p className="type-caption -mt-2 text-text-muted">{t.dossier.birthHint}</p>
      {owner && (
        <label className="type-body flex items-center gap-3 text-text">
          <input
            type="checkbox"
            checked={livesHere}
            onChange={(e) => setLivesHere(e.target.checked)}
            className="size-5 accent-(--color-action)"
          />
          {t.dossier.livesHere}
        </label>
      )}
      <ReasonField value={reason} onChange={setReason} />
      {!owner && (
        <button
          type="button"
          onClick={() => remove.mutate()}
          disabled={remove.isPending}
          className="type-caption-strong inline-flex items-center gap-1.5 self-start text-danger"
        >
          <Trash2 size={16} aria-hidden="true" />
          {t.dossier.removePerson}
        </button>
      )}
    </SheetForm>
  );
}

function AbsenceSheet({ data, onClose }: { data: Dossier; onClose: () => void }) {
  const [personId, setPersonId] = useState(data.people.find((p) => p.kind !== 'COMPANY')?.id ?? '');
  const [from, setFrom] = useState(thisMonth());
  const [to, setTo] = useState(thisMonth());
  const save = useSave(
    data.unitId,
    () => addAbsence(data.unitId, { personId, fromMonth: from, toMonth: to }),
    onClose,
  );
  return (
    <SheetForm
      title={t.dossier.addAbsence}
      onClose={onClose}
      onSubmit={() => save.mutate()}
      error={save.error}
      pending={save.isPending}
    >
      <Select
        label={t.dossier.person}
        value={personId}
        onChange={setPersonId}
        options={data.people
          .filter((p) => p.kind !== 'COMPANY')
          .map((p) => ({ value: p.id, label: p.name }))}
      />
      <div className="grid grid-cols-2 gap-3">
        <TextField
          label={t.dossier.fromMonth}
          type="month"
          value={from}
          required
          onCard
          onChange={(e) => setFrom(e.target.value)}
        />
        <TextField
          label={t.dossier.toMonth}
          type="month"
          value={to}
          min={from}
          required
          onCard
          onChange={(e) => setTo(e.target.value)}
        />
      </div>
    </SheetForm>
  );
}

function AnimalSheet({ unitId, onClose }: { unitId: string; onClose: () => void }) {
  const [kind, setKind] = useState<AnimalKind>('DOG');
  const [name, setName] = useState('');
  const [passport, setPassport] = useState('');
  const save = useSave(
    unitId,
    () => addAnimal(unitId, { kind, name: name.trim() || null, passport: passport.trim() || null }),
    onClose,
  );
  return (
    <SheetForm
      title={t.dossier.addAnimal}
      onClose={onClose}
      onSubmit={() => save.mutate()}
      error={save.error}
      pending={save.isPending}
    >
      <Select
        label={t.dossier.kind}
        value={kind}
        onChange={(v) => setKind(v as AnimalKind)}
        options={KINDS.map((k) => ({ value: k, label: t.dossier.animalKind[k] }))}
      />
      <TextField
        label={t.dossier.animalName}
        value={name}
        maxLength={60}
        onCard
        onChange={(e) => setName(e.target.value)}
      />
      <TextField
        label={t.dossier.passport}
        value={passport}
        maxLength={40}
        onCard
        onChange={(e) => setPassport(e.target.value)}
      />
    </SheetForm>
  );
}

function AddCompanySheet({ unitId, onClose }: { unitId: string; onClose: () => void }) {
  const [name, setName] = useState('');
  const [eik, setEik] = useState('');
  const [email, setEmail] = useState('');
  const [representative, setRepresentativeEmail] = useState('');
  const [reason, setReason] = useState('');
  const save = useSave(
    unitId,
    () =>
      addCompany(unitId, {
        name: name.trim(),
        eik,
        email: email.trim() || null,
        representativeEmail: representative.trim() || null,
        reason: reason.trim() || null,
      }),
    onClose,
  );
  return (
    <SheetForm
      title={t.dossier.addCompany}
      onClose={onClose}
      onSubmit={() => save.mutate()}
      error={save.error}
      pending={save.isPending}
    >
      <TextField
        label={t.dossier.companyName}
        value={name}
        required
        maxLength={160}
        onCard
        onChange={(e) => setName(e.target.value)}
      />
      <TextField
        label={t.dossier.eik}
        value={eik}
        required
        inputMode="numeric"
        maxLength={17}
        onCard
        onChange={(e) => setEik(e.target.value)}
      />
      <TextField
        label={t.dossier.companyEmail}
        type="email"
        value={email}
        onCard
        onChange={(e) => setEmail(e.target.value)}
      />
      <TextField
        label={t.dossier.representativeEmail}
        type="email"
        value={representative}
        onCard
        onChange={(e) => setRepresentativeEmail(e.target.value)}
      />
      <p className="type-caption -mt-2 text-text-muted">{t.dossier.representativeHint}</p>
      <ReasonField value={reason} onChange={setReason} />
    </SheetForm>
  );
}

function RepresentativeSheet({
  unitId,
  company,
  onClose,
}: {
  unitId: string;
  company: DossierPerson;
  onClose: () => void;
}) {
  const [email, setEmail] = useState('');
  const save = useSave(
    unitId,
    () => setRepresentative(unitId, company.id, email.trim() || null),
    onClose,
  );
  return (
    <SheetForm
      title={company.name}
      onClose={onClose}
      onSubmit={() => save.mutate()}
      error={save.error}
      pending={save.isPending}
    >
      <p className="type-caption -mt-2 text-text-muted">
        {company.eik && t.dossier.eikValue(company.eik)}
        {company.email && ` · ${company.email}`}
        {' · '}
        {company.representative
          ? t.dossier.through(company.representative)
          : t.dossier.noRepresentative}
      </p>
      <TextField
        label={t.dossier.representativeEmail}
        type="email"
        value={email}
        onCard
        onChange={(e) => setEmail(e.target.value)}
      />
      <p className="type-caption -mt-2 text-text-muted">{t.dossier.representativeHint}</p>
    </SheetForm>
  );
}
