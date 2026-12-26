import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ChevronRight, Clock, Plus } from 'lucide-react';
import { FormEvent, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router';
import { AppLayout } from '../../components/AppLayout';
import { Button } from '../../components/Button';
import { FormMessage } from '../../components/FormMessage';
import { TextField } from '../../components/TextField';
import { Skeleton } from '../../components/Skeleton';
import { ApiRequestError } from '../../lib/api-client';
import { errorMessage } from '../../lib/error-message';
import { t } from '../../strings';
import { BackButton, Group } from '../home/HelpScreen';
import { buildingKey, fetchRegister } from '../building/building-api';
import {
  BASES,
  CATEGORIES,
  changeBasis,
  currentMonth,
  euro,
  FeeBasis,
  FeeCategory,
  FeeRule,
  fetchRules,
  financeKey,
  monthName,
  parseEuro,
  saveRule,
  SplitBasis,
  stopRule,
} from './finance-api';
import { ConfirmDialog } from '../community/ui';

/**
 * "Правила за разпределение": the fees of a condominium. No Figma frame yet; it follows the
 * card-and-row grammar of the other management screens. Reached from 740:1204.
 */
export function FeeRulesScreen() {
  const { buildingId = '' } = useParams();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const condominiumId = params.get('condominium') ?? '';
  const rules = useQuery({
    queryKey: rulesKey(condominiumId),
    queryFn: () => fetchRules(condominiumId),
  });
  const base = `/buildings/${buildingId}/finance/rules`;

  return (
    <AppLayout
      leading={
        <BackButton onClick={() => navigate(`/buildings/${buildingId}/finance?view=management`)} />
      }
      title={t.finance.rules}
      description={t.finance.rulesHint}
    >
      {rules.isError && <FormMessage kind="error">{errorMessage(rules.error)}</FormMessage>}
      {rules.data && rules.data.length > 0 && (
        <GeneralRuleCard rules={rules.data} to={`${base}/general?condominium=${condominiumId}`} />
      )}
      {rules.data && rules.data.length > 0 && (
        <Group title={t.finance.category}>
          {byCategory(rules.data).map(({ category, shown, upcoming }) => (
            <li key={category} className="py-3.5">
              <Link
                to={`${base}/edit?condominium=${condominiumId}&rule=${shown.id}`}
                className="flex items-center gap-3"
              >
                <span className="min-w-0 flex-1">
                  <span className="type-body-strong block text-text">
                    {t.finance.categories[category]}
                  </span>
                  <span className="type-caption block text-text-muted">
                    {describe(shown, shown.starts > currentMonth())}
                  </span>
                </span>
                <ChevronRight
                  size={18}
                  strokeWidth={2}
                  className="text-text-muted"
                  aria-hidden="true"
                />
              </Link>
              {upcoming.map((rule) => (
                <Link
                  key={rule.id}
                  to={`${base}/edit?condominium=${condominiumId}&rule=${rule.id}`}
                  className="mt-2 flex items-start gap-2 rounded-lg bg-action-soft px-3 py-2"
                >
                  <Clock
                    size={16}
                    strokeWidth={2}
                    className="mt-0.5 shrink-0 text-action"
                    aria-hidden="true"
                  />
                  <span className="type-caption min-w-0 flex-1 text-action">
                    <span className="type-caption-strong">
                      {t.finance.upcomingVersion(
                        `${monthName(rule.starts)} ${rule.starts.slice(0, 4)}`,
                      )}
                    </span>{' '}
                    {describe(rule, false)}
                  </span>
                </Link>
              ))}
            </li>
          ))}
        </Group>
      )}
      {rules.data && rules.data.length === 0 && (
        <p className="type-body mb-5 text-text-muted">{t.finance.noRulesHint}</p>
      )}
      <Link to={`${base}/edit?condominium=${condominiumId}`} className="mt-auto">
        <Button tabIndex={-1}>
          <Plus size={20} aria-hidden="true" />
          {t.finance.addRule}
        </Button>
      </Link>
    </AppLayout>
  );
}

/** Adding a category, or a new version of one (the old version ends where the new one starts). */
export function FeeRuleEditScreen() {
  const { buildingId = '' } = useParams();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const condominiumId = params.get('condominium') ?? '';
  const ruleId = params.get('rule');
  const rules = useQuery({
    queryKey: rulesKey(condominiumId),
    queryFn: () => fetchRules(condominiumId),
  });
  const existing = rules.data?.find((rule) => rule.id === ruleId);
  const back = () =>
    navigate(`/buildings/${buildingId}/finance/rules?condominium=${condominiumId}`);

  if (ruleId && !existing) {
    return (
      <AppLayout leading={<BackButton onClick={back} />} title={t.finance.editRule}>
        {rules.isError ? (
          <FormMessage kind="error">{errorMessage(rules.error)}</FormMessage>
        ) : (
          <Skeleton />
        )}
      </AppLayout>
    );
  }
  return (
    <RuleForm
      key={existing?.id ?? 'new'}
      rule={existing}
      onBack={back}
      onSaved={() => {
        queryClient.invalidateQueries({ queryKey: financeKey(buildingId) });
        queryClient.invalidateQueries({ queryKey: rulesKey(condominiumId) });
        back();
      }}
      condominiumId={condominiumId}
    />
  );
}

function RuleForm({
  rule,
  condominiumId,
  onBack,
  onSaved,
}: {
  rule: FeeRule | undefined;
  condominiumId: string;
  onBack: () => void;
  onSaved: () => void;
}) {
  const [category, setCategory] = useState<FeeCategory>(rule?.category ?? 'CLEANING');
  const [basis, setBasis] = useState<FeeBasis>(rule?.basis ?? 'PER_UNIT');
  const [amount, setAmount] = useState(
    rule ? (rule.amountCents / 100).toFixed(2).replace('.', ',') : '',
  );
  const [dueDay, setDueDay] = useState(String(rule?.dueDay ?? 10));
  const months = nextMonths(3);
  const [starts, setStarts] = useState(months[rule ? 1 : 0]!);
  const [checked, setChecked] = useState(false);
  const [decision, setDecision] = useState(rule?.decision ?? '');
  const { buildingId = '' } = useParams();
  const register = useQuery({
    queryKey: [...buildingKey(buildingId), 'register'],
    queryFn: () => fetchRegister(buildingId),
    enabled: basis === 'CUSTOM',
  });
  const units = (register.data?.units ?? []).filter((u) => u.condominiumId === condominiumId);
  const [perUnit, setPerUnit] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      Object.entries(rule?.unitAmounts ?? {}).map(([id, c]) => [
        id,
        (c / 100).toFixed(2).replace('.', ','),
      ]),
    ),
  );
  const unitCents = units.map((u) => ({
    unitId: u.id,
    amountCents: parseEuro(perUnit[u.id] ?? '') ?? 0,
  }));
  const customTotal = unitCents.reduce((sum, u) => sum + u.amountCents, 0);
  const custom = basis === 'CUSTOM';
  const cents = custom ? customTotal : parseEuro(amount);
  const decisionValid = decision.trim().length >= 3;
  const day = Number(dueDay);
  const dayValid = Number.isInteger(day) && day >= 1 && day <= 28;

  const save = useMutation({
    mutationFn: () =>
      saveRule(condominiumId, {
        category,
        basis,
        amountCents: cents!,
        dueDay: day,
        starts,
        decision: decision.trim(),
        unitAmounts: custom ? unitCents.filter((u) => u.amountCents > 0) : undefined,
      }),
    onSuccess: onSaved,
  });
  const [confirmStop, setConfirmStop] = useState(false);
  const stop = useMutation({ mutationFn: () => stopRule(rule!.id), onSuccess: onSaved });

  function submit(event: FormEvent) {
    event.preventDefault();
    setChecked(true);
    if (cents && cents > 0 && dayValid && decisionValid) save.mutate();
  }

  const error = save.error ?? stop.error;
  return (
    <AppLayout
      leading={<BackButton onClick={onBack} />}
      title={rule ? t.finance.editRule : t.finance.newRule}
    >
      <form noValidate onSubmit={submit} className="flex flex-1 flex-col gap-5">
        <fieldset>
          <legend className="type-label mb-2 text-text">{t.finance.category}</legend>
          <div className="flex flex-wrap gap-2">
            {CATEGORIES.map((value) => (
              <Chip
                key={value}
                selected={category === value}
                disabled={Boolean(rule)}
                onClick={() => setCategory(value)}
              >
                {t.finance.categories[value]}
              </Chip>
            ))}
          </div>
        </fieldset>
        <fieldset>
          <legend className="type-label mb-2 text-text">{t.finance.basis}</legend>
          <div className="flex flex-col gap-2">
            {BASES.map((value) => (
              <button
                key={value}
                type="button"
                aria-pressed={basis === value}
                onClick={() => setBasis(value)}
                className={`rounded-md px-4 py-3 text-left outline-1 -outline-offset-1 ${basis === value ? 'bg-action-soft outline-action' : 'bg-surface outline-border'}`}
              >
                <span className="type-body-strong block text-text">{t.finance.bases[value]}</span>
                {basis === value && (
                  <span className="type-caption mt-1 block text-text-muted">
                    {t.finance.basisHelp[value]}
                    {value === 'PER_PERSON' && ANIMAL_CATEGORIES.includes(category) && (
                      <> {t.finance.animalsCounted}</>
                    )}
                  </span>
                )}
              </button>
            ))}
          </div>
        </fieldset>
        {custom ? (
          <fieldset className="flex flex-col gap-2">
            <legend className="type-label mb-2 text-text">{t.finance.unitAmountsTitle}</legend>
            {units.map((u) => (
              <label key={u.id} className="flex items-center gap-3">
                <span className="type-body min-w-0 flex-1 text-text">
                  {t.finance.unitLabel(u.number, u.entrance)}
                </span>
                <input
                  inputMode="decimal"
                  placeholder="0,00"
                  value={perUnit[u.id] ?? ''}
                  onChange={(e) => setPerUnit((all) => ({ ...all, [u.id]: e.target.value }))}
                  className="type-input h-11 w-28 rounded-md border border-border-strong bg-surface px-3 text-right text-text"
                />
              </label>
            ))}
            <p className="type-body-strong text-right text-text">
              {t.finance.unitAmountsTotal(euro(customTotal))}
            </p>
            {checked && customTotal <= 0 && (
              <p role="alert" className="type-caption text-danger">
                {t.finance.amountInvalid}
              </p>
            )}
          </fieldset>
        ) : (
          <TextField
            label={t.finance.amount}
            inputMode="decimal"
            placeholder={t.finance.amountPlaceholder}
            value={amount}
            onChange={(event) => setAmount(event.target.value)}
            error={checked && !(cents && cents > 0) ? t.finance.amountInvalid : undefined}
          />
        )}
        <TextField
          label={t.finance.decision}
          placeholder={t.finance.decisionPlaceholder}
          value={decision}
          maxLength={200}
          onChange={(event) => setDecision(event.target.value)}
          error={checked && !decisionValid ? t.finance.decisionRequired : undefined}
        />
        <p className="type-caption -mt-3 text-text-muted">{t.finance.decisionHint}</p>
        <TextField
          label={t.finance.dueDayLabel}
          inputMode="numeric"
          value={dueDay}
          onChange={(event) => setDueDay(event.target.value.replace(/\D/g, '').slice(0, 2))}
          error={checked && !dayValid ? t.finance.dueDayInvalid : undefined}
        />
        <label className="flex flex-col gap-2">
          <span className="type-label text-text">{t.finance.startsLabel}</span>
          <select
            value={starts}
            onChange={(event) => setStarts(event.target.value)}
            className="type-input h-(--control-height) rounded-md border border-border-strong bg-surface px-4 text-text"
          >
            {months.map((month) => (
              <option key={month} value={month}>
                {monthName(month, true)} {month.slice(0, 4)}
              </option>
            ))}
          </select>
        </label>
        {error ? <FormMessage kind="error">{fieldMessage(error)}</FormMessage> : null}
        <div className="mt-auto flex flex-col gap-3">
          <Button type="submit" loading={save.isPending}>
            {t.finance.save}
          </Button>
          {rule && (
            <Button
              variant="secondary"
              className="text-danger"
              loading={stop.isPending}
              onClick={() => setConfirmStop(true)}
            >
              {t.finance.stop}
            </Button>
          )}
          {confirmStop && (
            <ConfirmDialog
              title={t.finance.stop}
              text={t.finance.stopConfirm}
              confirm={t.finance.stop}
              busy={stop.isPending}
              onConfirm={() => {
                setConfirmStop(false);
                stop.mutate();
              }}
              onCancel={() => setConfirmStop(false)}
            />
          )}
        </div>
      </form>
    </AppLayout>
  );
}

function Chip({
  selected,
  disabled,
  onClick,
  children,
}: {
  selected: boolean;
  disabled: boolean;
  onClick: () => void;
  children: string;
}) {
  return (
    <button
      type="button"
      aria-pressed={selected}
      disabled={disabled && !selected}
      onClick={onClick}
      className={`type-caption-strong h-8 rounded-pill px-3 disabled:opacity-40 ${selected ? 'bg-action text-action-text' : 'bg-surface text-action'}`}
    >
      {children}
    </button>
  );
}

/** ЗУЕС чл. 51, ал. 7: in a split by people, animals count for these (as the server does). */
const ANIMAL_CATEGORIES: FeeCategory[] = ['ELECTRICITY', 'CLEANING', 'ELEVATOR'];

const rulesKey = (condominiumId: string) => ['fee-rules', condominiumId] as const;

/**
 * One entry per category: the version that applies this month (or, if none does yet, the first
 * one to come), and the versions that start later. Versions that have ended are left out here;
 * they stay in the charges they made and in the reports.
 */
function byCategory(rules: FeeRule[]) {
  const now = currentMonth();
  return CATEGORIES.flatMap((category) => {
    const versions = rules
      .filter((r) => r.category === category && (r.ends === null || r.ends > now))
      .sort((a, b) => a.starts.localeCompare(b.starts));
    const [shown, ...upcoming] = versions;
    return shown ? [{ category, shown, upcoming }] : [];
  });
}

/** `withStart`: "от октомври 2026" is left out where it says nothing (the version applies now). */
function describe(rule: FeeRule, withStart = true): string {
  const amount = euro(rule.amountCents);
  const parts = [
    rule.basis === 'PER_UNIT'
      ? t.finance.perUnit(amount)
      : rule.basis === 'BY_IDEAL_PARTS'
        ? t.finance.byIdealParts(amount)
        : rule.basis === 'PER_PERSON'
          ? t.finance.perPerson(amount)
          : rule.basis === 'CUSTOM'
            ? t.finance.custom(amount)
            : t.finance.splitTotal(amount),
  ];
  if (withStart) {
    parts.push(t.finance.fromMonth(`${monthName(rule.starts)} ${rule.starts.slice(0, 4)}`));
  }
  if (rule.ends) {
    const last = new Date(Number(rule.ends.slice(0, 4)), Number(rule.ends.slice(5, 7)) - 2, 1);
    parts.push(t.finance.untilMonth(t.home.months[last.getMonth()]!));
  }
  parts.push(t.finance.dueDay(rule.dueDay));
  if (rule.decision) parts.push(rule.decision);
  return parts.join(' · ');
}

/** This month and the next ones, as "YYYY-MM-01". The server refuses a month that is already charged. */
function nextMonths(count: number): string[] {
  const [year, month] = currentMonth().split('-').map(Number);
  return Array.from({ length: count }, (_, i) => {
    const date = new Date(year!, month! - 1 + i, 1);
    return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-01`;
  });
}

function fieldMessage(error: unknown): string {
  if (error instanceof ApiRequestError && Object.keys(error.fields).length) {
    return Object.values(error.fields)[0]!;
  }
  return errorMessage(error);
}

/** The rules that apply from the first month not charged yet: the newest version of each category. */
function currentRules(rules: FeeRule[]): FeeRule[] {
  const newest = new Map<FeeCategory, FeeRule>();
  for (const rule of [...rules].sort((a, b) => a.starts.localeCompare(b.starts))) {
    newest.set(rule.category, rule);
  }
  return [...newest.values()];
}

/** Which categories can follow the general rule, and why the others cannot. */
function lockedReason(rule: FeeRule): string | null {
  if (rule.category === 'REPAIR_FUND') return t.finance.general.repairFundLocked;
  if (rule.basis === 'CUSTOM') return t.finance.general.customLocked;
  return null;
}

/** „Общо правило“: the split most categories use, and the way to change many at once. */
function GeneralRuleCard({ rules, to }: { rules: FeeRule[]; to: string }) {
  const current = currentRules(rules);
  const eligible = current.filter((r) => !lockedReason(r));
  if (eligible.length === 0) return null;
  // The repair fund (and plans set per unit) are listed below but never follow the general rule.
  const apart = current.length - eligible.length;
  const counts = new Map<FeeBasis, number>();
  for (const r of eligible) counts.set(r.basis, (counts.get(r.basis) ?? 0) + 1);
  const [common, howMany] = [...counts.entries()].sort((a, b) => b[1] - a[1])[0]!;
  return (
    <section className="mb-5 rounded-xl bg-surface p-4">
      <div className="flex items-center justify-between gap-3">
        <h2 className="type-body-strong text-text">{t.finance.general.title}</h2>
        <Link to={to} className="type-caption-strong text-action">
          {t.finance.general.change}
        </Link>
      </div>
      <p className="type-title-3 mt-1 text-action">{t.finance.bases[common]}</p>
      <p className="type-caption mt-1 text-text-muted">
        {t.finance.general.summary(howMany, eligible.length)}
        {apart > 0 && ` · ${t.finance.general.apart(apart)}`}
      </p>
    </section>
  );
}

/** Changing the split of many categories at once: choose, preview, apply (ЗУЕС чл. 51, ал. 9). */
export function GeneralRuleScreen() {
  const { buildingId = '' } = useParams();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const condominiumId = params.get('condominium') ?? '';
  const rules = useQuery({
    queryKey: rulesKey(condominiumId),
    queryFn: () => fetchRules(condominiumId),
  });
  const current = rules.data ? currentRules(rules.data) : [];
  const [basis, setBasis] = useState<SplitBasis>('PER_PERSON');
  const [picked, setPicked] = useState<Set<FeeCategory> | null>(null);
  const [decision, setDecision] = useState('');
  const [checked, setChecked] = useState(false);
  const eligible = current.filter((r) => !lockedReason(r)).map((r) => r.category);
  const chosen = picked ?? new Set(eligible);
  const decisionValid = decision.trim().length >= 3;
  const back = () =>
    navigate(`/buildings/${buildingId}/finance/rules?condominium=${condominiumId}`);
  const body = (apply: boolean) => ({
    basis,
    categories: eligible.filter((c) => chosen.has(c)),
    decision: decision.trim(),
    apply,
  });
  const preview = useMutation({ mutationFn: () => changeBasis(condominiumId, body(false)) });
  const apply = useMutation({
    mutationFn: () => changeBasis(condominiumId, body(true)),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: financeKey(buildingId) });
      void queryClient.invalidateQueries({ queryKey: rulesKey(condominiumId) });
      back();
    },
  });
  const toggle = (category: FeeCategory) => {
    const next = new Set(chosen);
    if (next.has(category)) next.delete(category);
    else next.add(category);
    setPicked(next);
    preview.reset();
  };
  const ready = decisionValid && chosen.size > 0;

  return (
    <AppLayout
      leading={<BackButton onClick={back} />}
      title={t.finance.general.title}
      description={t.finance.general.hint}
    >
      <div className="flex flex-1 flex-col gap-5">
        <fieldset>
          <legend className="type-label mb-2 text-text">{t.finance.basis}</legend>
          <div className="flex flex-col gap-2">
            {BASES.filter((b): b is SplitBasis => b !== 'CUSTOM').map((value) => (
              <button
                key={value}
                type="button"
                aria-pressed={basis === value}
                onClick={() => {
                  setBasis(value);
                  preview.reset();
                }}
                className={`rounded-md px-4 py-3 text-left outline-1 -outline-offset-1 ${basis === value ? 'bg-action-soft outline-action' : 'bg-surface outline-border'}`}
              >
                <span className="type-body-strong block text-text">{t.finance.bases[value]}</span>
                {basis === value && (
                  <span className="type-caption mt-1 block text-text-muted">
                    {t.finance.basisHelp[value]}
                  </span>
                )}
              </button>
            ))}
          </div>
        </fieldset>

        <fieldset>
          <legend className="type-label mb-2 text-text">{t.finance.general.which}</legend>
          <ul className="flex flex-col divide-y divide-border rounded-xl bg-surface px-4">
            {current.map((rule) => {
              const locked = lockedReason(rule);
              return (
                <li key={rule.category}>
                  <label className="flex items-center gap-3 py-3">
                    <input
                      type="checkbox"
                      disabled={Boolean(locked)}
                      checked={!locked && chosen.has(rule.category)}
                      onChange={() => toggle(rule.category)}
                      className="size-5 accent-(--color-action)"
                    />
                    <span className="min-w-0 flex-1">
                      <span className="type-body-strong block text-text">
                        {t.finance.categories[rule.category]}
                      </span>
                      <span className="type-caption block text-text-muted">
                        {locked ?? describe(rule)}
                      </span>
                    </span>
                  </label>
                </li>
              );
            })}
          </ul>
        </fieldset>

        <TextField
          label={t.finance.decision}
          placeholder={t.finance.decisionPlaceholder}
          value={decision}
          maxLength={200}
          onChange={(event) => setDecision(event.target.value)}
          error={checked && !decisionValid ? t.finance.decisionRequired : undefined}
        />

        {preview.data && (
          <section className="flex flex-col gap-3">
            <h2 className="type-body-strong text-text">{t.finance.general.previewTitle}</h2>
            {preview.data.changes.map((change) => (
              <details key={change.category} className="rounded-xl bg-surface p-4">
                <summary className="cursor-pointer">
                  <span className="type-body-strong text-text">
                    {t.finance.categories[change.category]}
                  </span>
                  <span className="type-caption block text-text-muted">
                    {t.finance.general.previewLine(
                      euro(change.oldAmountCents),
                      t.finance.bases[change.oldBasis],
                      euro(change.newAmountCents),
                      `${monthName(change.starts)} ${change.starts.slice(0, 4)}`,
                    )}
                  </span>
                </summary>
                <ul className="mt-2 flex flex-col">
                  {change.units.map((u) => (
                    <li key={u.unit} className="type-caption flex justify-between py-1 text-text">
                      <span>{u.unit}</span>
                      <span>{euro(u.amountCents)}</span>
                    </li>
                  ))}
                </ul>
              </details>
            ))}
          </section>
        )}
        {(preview.error ?? apply.error) ? (
          <FormMessage kind="error">{fieldMessage(preview.error ?? apply.error)}</FormMessage>
        ) : null}

        <div className="mt-auto flex flex-col gap-3">
          {preview.data ? (
            <Button loading={apply.isPending} onClick={() => apply.mutate()}>
              {t.finance.general.apply(preview.data.changes.length)}
            </Button>
          ) : (
            <Button
              loading={preview.isPending}
              onClick={() => {
                setChecked(true);
                if (ready) preview.mutate();
              }}
            >
              {t.finance.general.previewButton}
            </Button>
          )}
        </div>
      </div>
    </AppLayout>
  );
}
