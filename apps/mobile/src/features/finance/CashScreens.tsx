import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ArrowDownLeft,
  Check,
  ChevronRight,
  FileText,
  Landmark,
  Minus,
  Plus,
  Undo2,
  Wrench,
} from 'lucide-react';
import { ChangeEvent, FormEvent, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router';
import { Button } from '../../components/Button';
import { Checkbox } from '../../components/Checkbox';
import { FormMessage } from '../../components/FormMessage';
import { PhotoBand } from '../../components/PhotoBand';
import { TextField } from '../../components/TextField';
import { ApiRequestError } from '../../lib/api-client';
import { errorMessage, fieldErrorMessage } from '../../lib/error-message';
import { t } from '../../strings/bg';
import {
  BookEntry,
  cashKey,
  DocumentInfo,
  fetchBook,
  fetchCashUnit,
  fetchCashUnits,
  fetchReceipt,
  receiptNumber,
  recordExpense,
  recordIncome,
  reverseRecord,
  shareReceiptPdf,
  uploadDocument,
} from './cash-api';
import { CATEGORIES, dayMonth, euro, FeeCategory, financeKey, parseEuro } from './finance-api';
import { FinanceLayout, InfoRow } from './FinanceLayout';
import { ItemizedMonth, WholeMonth } from './PaymentScreens';

function useIds() {
  const { buildingId = '' } = useParams();
  const [params] = useSearchParams();
  return { buildingId, condominiumId: params.get('condominium') ?? '' };
}

const cashPath = (buildingId: string, condominiumId: string, page = '') =>
  `/buildings/${buildingId}/finance/cash${page}?condominium=${condominiumId}`;

/** "Касова книга" (Figma 740:1511). Manager and controller only. */
export function CashBookScreen() {
  const { buildingId, condominiumId } = useIds();
  const [filter, setFilter] = useState<'ALL' | BookEntry['kind']>('ALL');
  const book = useQuery({
    queryKey: [...cashKey(buildingId), 'book', condominiumId],
    queryFn: () => fetchBook(buildingId, condominiumId),
  });
  const data = book.data;
  // The opening balance is money in, so "Приходи" shows it too.
  const entries =
    data?.entries.filter(
      (e) => filter === 'ALL' || e.kind === filter || (filter === 'INCOME' && e.kind === 'OPENING'),
    ) ?? [];

  return (
    <FinanceLayout
      buildingId={buildingId}
      title={t.cash.book}
      back={`/buildings/${buildingId}/finance?view=management`}
    >
      {book.isError && <FormMessage kind="error">{errorMessage(book.error)}</FormMessage>}
      {data && (
        <div className="flex flex-col gap-3.5">
          <section className="rounded-xl bg-surface p-4">
            <p className="type-caption text-text-muted">{t.cash.balance}</p>
            <p className="type-display mt-1 text-action">{euro(data.balanceCents)}</p>
            {data.canRecord && (
              <div className="mt-4 grid grid-cols-2 gap-2.5">
                <Link
                  to={cashPath(buildingId, condominiumId, '/income')}
                  className="type-caption-strong flex h-10 items-center justify-center gap-1.5 rounded-pill bg-action-soft text-action"
                >
                  <Plus size={16} strokeWidth={2.4} aria-hidden="true" />
                  {t.cash.income}
                </Link>
                <Link
                  to={cashPath(buildingId, condominiumId, '/expense')}
                  className="type-caption-strong flex h-10 items-center justify-center gap-1.5 rounded-pill bg-action-soft text-action"
                >
                  <Minus size={16} strokeWidth={2.4} aria-hidden="true" />
                  {t.cash.expense}
                </Link>
              </div>
            )}
          </section>
          {data.canRecord && !data.openingBalance && (
            <Link
              to={cashPath(buildingId, condominiumId, '/opening')}
              className="flex items-center gap-3 rounded-xl bg-surface p-4"
            >
              <span
                className="flex size-10 shrink-0 items-center justify-center rounded-md bg-success-bg text-success"
                aria-hidden="true"
              >
                <Landmark size={20} />
              </span>
              <span className="min-w-0 flex-1">
                <span className="type-body-strong block text-text">{t.cash.openingAction}</span>
                <span className="type-caption block text-text-muted">{t.cash.openingPrompt}</span>
              </span>
              <ChevronRight size={20} className="shrink-0 text-text-muted" aria-hidden="true" />
            </Link>
          )}
          <div className="flex flex-wrap gap-2" role="group">
            {(['ALL', 'INCOME', 'EXPENSE', 'REVERSAL'] as const).map((value) => (
              <button
                key={value}
                type="button"
                aria-pressed={filter === value}
                onClick={() => setFilter(value)}
                className={`type-caption-strong h-8 rounded-pill px-3.5 ${filter === value ? 'bg-action text-action-text' : 'bg-surface text-text'}`}
              >
                {t.cash.filters[value]}
              </button>
            ))}
          </div>
          <section className="rounded-xl bg-surface px-4 py-1">
            {entries.length === 0 ? (
              <p className="type-body py-3 text-text-muted">{t.cash.empty}</p>
            ) : (
              <ul>
                {entries.map((entry) => (
                  <BookRow
                    key={`${entry.kind}-${entry.id}`}
                    entry={entry}
                    buildingId={buildingId}
                  />
                ))}
              </ul>
            )}
          </section>
          {data.undocumentedThisMonthCents > 0 && (
            <p className="type-caption-strong px-1 text-warning">
              {t.cash.undocumented(euro(data.undocumentedThisMonthCents))}
            </p>
          )}
          <p className="type-caption px-1 text-text-muted">{t.cash.neverDeleted}</p>
        </div>
      )}
    </FinanceLayout>
  );
}

function BookRow({ entry, buildingId }: { entry: BookEntry; buildingId: string }) {
  const icon =
    entry.kind === 'OPENING' ? (
      <Landmark size={20} aria-hidden="true" />
    ) : entry.kind === 'INCOME' ? (
      <ArrowDownLeft size={20} aria-hidden="true" />
    ) : entry.kind === 'REVERSAL' ? (
      <Undo2 size={20} aria-hidden="true" />
    ) : entry.noDocument ? (
      <Wrench size={20} aria-hidden="true" />
    ) : (
      <FileText size={20} aria-hidden="true" />
    );
  const money = entry.kind === 'INCOME' || entry.kind === 'OPENING';
  const tile = money
    ? 'bg-success-bg text-success'
    : entry.kind === 'REVERSAL'
      ? 'bg-bg text-text-muted'
      : entry.noDocument
        ? 'bg-warning-bg text-warning'
        : 'bg-action-soft text-action';
  const target =
    entry.kind === 'INCOME'
      ? `/buildings/${buildingId}/finance/cash/receipts/${entry.id}`
      : entry.kind === 'EXPENSE'
        ? `/buildings/${buildingId}/finance/expenses/${entry.id}`
        : entry.kind === 'OPENING'
          ? `/buildings/${buildingId}/finance/cash/opening/${entry.id}`
          : null;
  const status = entry.status ? t.cash.status[entry.status] : '';
  const body = (
    <>
      <span className={`flex size-10 shrink-0 items-center justify-center rounded-md ${tile}`}>
        {icon}
      </span>
      <span className="min-w-0 flex-1">
        <span
          className={`type-body-strong block truncate ${entry.reversed ? 'text-text-muted line-through' : 'text-text'}`}
        >
          {entry.title}
        </span>
        <span className="type-caption block truncate text-text-muted">
          {entry.noDocument && <span className="text-warning">{t.cash.noDocument}</span>}
          {entry.noDocument ? ` · ${entry.detail.split(' · ').slice(1).join(' · ')}` : entry.detail}
          {status ? ` · ${status}` : ''}
          {entry.reversed ? ` · ${t.cash.reversedTag}` : ''}
        </span>
      </span>
      <span className="flex shrink-0 flex-col items-end">
        <span
          className={`type-body-strong ${money ? 'text-success' : entry.kind === 'REVERSAL' ? 'text-text-muted' : 'text-text'}`}
        >
          {entry.amountCents > 0 ? '+' : '−'}
          {euro(Math.abs(entry.amountCents))}
        </span>
        <span className="type-micro text-text-muted">{dayMonth(entry.createdAt.slice(0, 10))}</span>
      </span>
    </>
  );
  return (
    <li className="border-b border-border last:border-b-0">
      {target ? (
        <Link to={target} className="flex items-center gap-3 py-3">
          {body}
        </Link>
      ) : (
        <div className="flex items-center gap-3 py-3">{body}</div>
      )}
    </li>
  );
}

/** "Приход в брой" (Figma 740:1431): cash for some charges of one apartment, then a receipt. */
export function CashIncomeScreen() {
  const { buildingId, condominiumId } = useIds();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [unitId, setUnitId] = useState('');
  const [selected, setSelected] = useState<Set<string> | null>(null);
  const units = useQuery({
    queryKey: ['cash-units', condominiumId],
    queryFn: () => fetchCashUnits(condominiumId),
  });
  const unit = useQuery({
    queryKey: ['cash-unit', condominiumId, unitId],
    queryFn: () => fetchCashUnit(condominiumId, unitId),
    enabled: Boolean(unitId),
  });
  const book = useQuery({
    queryKey: [...cashKey(buildingId), 'book', condominiumId],
    queryFn: () => fetchBook(buildingId, condominiumId),
  });
  const months = useMemo(
    () => unit.data?.finance.months.filter((m) => m.dueCents > 0) ?? [],
    [unit.data],
  );
  const allIds = useMemo(
    () => months.flatMap((m) => m.items.filter((i) => i.dueCents > 0).map((i) => i.id)),
    [months],
  );
  const chosen = selected ?? new Set(allIds);
  const dueOf = (id: string) =>
    months.flatMap((m) => m.items).find((i) => i.id === id)?.dueCents ?? 0;
  const total = [...chosen].reduce((sum, id) => sum + dueOf(id), 0);
  const all = months.reduce((sum, m) => sum + m.dueCents, 0);
  const monthCount = months.filter((m) => m.items.some((i) => chosen.has(i.id))).length;

  const save = useMutation({
    mutationFn: () => recordIncome(condominiumId, unitId, [...chosen]),
    onSuccess: (receipt) => {
      queryClient.invalidateQueries({ queryKey: financeKey(buildingId) });
      navigate(`/buildings/${buildingId}/finance/cash/receipts/${receipt.id}?new=1`, {
        replace: true,
      });
    },
  });

  function toggle(ids: string[], on: boolean) {
    const next = new Set(chosen);
    ids.forEach((id) => (on ? next.add(id) : next.delete(id)));
    setSelected(next);
  }

  return (
    <FinanceLayout
      buildingId={buildingId}
      title={t.cash.incomeTitle}
      back={cashPath(buildingId, condominiumId)}
      bottom={
        months.length > 0 ? (
          <>
            <p className="type-caption text-text-muted">{t.cash.received}</p>
            <div className="mt-1 flex items-baseline justify-between gap-3">
              <p className="type-display text-action">{euro(total)}</p>
              <p className="type-caption text-text-muted">
                {total === all
                  ? t.finance.itemsMonths(chosen.size, monthCount)
                  : t.finance.remaining(euro(all - total))}
              </p>
            </div>
            {save.isError && (
              <div className="mt-3">
                <FormMessage kind="error">{fieldErrorMessage(save.error)}</FormMessage>
              </div>
            )}
            <Button
              className="mt-4"
              disabled={total === 0}
              loading={save.isPending}
              onClick={() => save.mutate()}
            >
              {t.cash.recordIncome}
            </Button>
            {book.data && (
              <p className="type-caption mt-3 text-center text-text-muted">
                {t.cash.nextReceipt(receiptNumber(book.data.nextReceiptNumber))}
              </p>
            )}
          </>
        ) : undefined
      }
    >
      <label className="flex flex-col gap-2">
        <span className="type-label text-text">{t.cash.unit}</span>
        <select
          value={unitId}
          onChange={(event) => {
            setUnitId(event.target.value);
            setSelected(null);
          }}
          className="type-input h-(--control-height) rounded-md bg-surface px-4 text-text"
        >
          <option value="">{t.cash.chooseUnit}</option>
          {units.data?.map((u) => (
            <option key={u.unitId} value={u.unitId}>
              {u.unitLabel}
            </option>
          ))}
        </select>
      </label>
      {unit.data && (
        <p className="type-caption mt-2 px-1 text-text-muted">
          {t.cash.owner(unit.data.unit.payerName, unit.data.unit.registered)}
        </p>
      )}
      <div className="mt-4 flex flex-col gap-3.5">
        {unit.data && months.length === 0 && (
          <p className="type-body text-text-muted">{t.cash.nothingDue}</p>
        )}
        {months.map((month, index) =>
          index === 0 ? (
            <ItemizedMonth key={month.period} month={month} chosen={chosen} onToggle={toggle} />
          ) : (
            <WholeMonth key={month.period} month={month} chosen={chosen} onToggle={toggle} />
          ),
        )}
      </div>
    </FinanceLayout>
  );
}

/** "Разписката е записана" (Figma 740:2194), and the same receipt opened later from the book. */
export function ReceiptScreen() {
  const { buildingId = '', receiptId = '' } = useParams();
  const [params] = useSearchParams();
  const queryClient = useQueryClient();
  const [notice, setNotice] = useState<string | null>(null);
  const query = useQuery({
    queryKey: ['receipt', receiptId],
    queryFn: () => fetchReceipt(receiptId),
  });
  const receipt = query.data;
  const fresh = params.get('new') === '1';
  const reverse = useMutation({
    mutationFn: (reason: string) => reverseRecord({ receiptId }, reason),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['receipt', receiptId] });
      queryClient.invalidateQueries({ queryKey: financeKey(buildingId) });
    },
  });

  if (!receipt) {
    return (
      <div className="app-column flex flex-col">
        <PhotoBand />
        <main className="flex flex-1 items-center justify-center px-6">
          {query.isError ? (
            <FormMessage kind="error">{errorMessage(query.error)}</FormMessage>
          ) : (
            <p className="type-body text-text-muted">{t.common.loading}</p>
          )}
        </main>
      </div>
    );
  }

  const number = receiptNumber(receipt.number);
  const date = new Date(receipt.createdAt);
  const when = `${date.toLocaleDateString('bg-BG')}, ${date.toLocaleTimeString('bg-BG', { hour: '2-digit', minute: '2-digit' })}`;
  async function share() {
    setNotice(null);
    try {
      await shareReceiptPdf(receipt!.id, receipt!.number);
    } catch (error) {
      setNotice(errorMessage(error));
    }
  }

  return (
    <div className="app-column flex flex-col">
      <PhotoBand />
      <main className="relative flex flex-1 flex-col px-6 pt-[max(72px,calc(env(safe-area-inset-top)+48px))] pb-[max(32px,env(safe-area-inset-bottom))]">
        <span
          className="mx-auto flex size-16 items-center justify-center rounded-pill bg-success-bg text-success"
          aria-hidden="true"
        >
          <Check size={30} strokeWidth={2.2} />
        </span>
        <h1 className="type-title-1 mt-6 text-center text-text">
          {fresh ? t.cash.receiptSaved : t.cash.receiptTitle}
        </h1>
        {fresh && (
          <p className="type-body mt-3 text-center text-text-muted">
            {t.cash.receiptText(euro(receipt.amountCents), receipt.unitLabel)}
          </p>
        )}
        <section className="mt-6 rounded-xl bg-surface p-4">
          <p className="type-caption text-text-muted">{t.cash.receiptNumber}</p>
          <p
            className={`type-display mt-1 ${receipt.reversed ? 'text-text-muted line-through' : 'text-action'}`}
          >
            {number}
          </p>
        </section>
        <dl className="mt-3 rounded-xl bg-surface p-4">
          <InfoRow label={t.cash.receiptRows.unit}>{receipt.unitLabel}</InfoRow>
          <InfoRow label={t.cash.receiptRows.payer}>
            {receipt.payerName || t.cash.payerUnknown}
            {receipt.registered ? '' : ` · ${t.cash.withoutProfile}`}
          </InfoRow>
          <InfoRow label={t.cash.receiptRows.covers}>{receipt.covers}</InfoRow>
          <InfoRow label={t.cash.receiptRows.amount}>{euro(receipt.amountCents)}</InfoRow>
          <InfoRow label={t.cash.receiptRows.receivedBy}>
            {receipt.receivedBy} · {when}
          </InfoRow>
        </dl>
        {receipt.reversed && (
          <div className="mt-3">
            <FormMessage kind="error">{t.cash.reversedReceipt}</FormMessage>
          </div>
        )}
        {notice && (
          <div className="mt-3">
            <FormMessage kind="error">{notice}</FormMessage>
          </div>
        )}
        {reverse.isError && (
          <div className="mt-3">
            <FormMessage kind="error">{fieldErrorMessage(reverse.error)}</FormMessage>
          </div>
        )}
        <div className="mt-auto flex flex-col gap-3 pt-8">
          {!receipt.reversed && <Button onClick={share}>{t.cash.share}</Button>}
          <Link to={cashPath(buildingId, receipt.condominiumId)}>
            <Button variant="secondary" tabIndex={-1}>
              {t.cash.toBook}
            </Button>
          </Link>
          {!receipt.reversed && (
            <ReverseButton
              pending={reverse.isPending}
              onReason={(reason) => reverse.mutate(reason)}
            />
          )}
        </div>
      </main>
    </div>
  );
}

/** Asks for the reason, then reverses. Shown only where the server allows it; it checks again anyway. */
export function ReverseButton({
  pending,
  onReason,
}: {
  pending: boolean;
  onReason: (reason: string) => void;
}) {
  return (
    <button
      type="button"
      disabled={pending}
      onClick={() => {
        const reason = window.prompt(t.cash.reversePrompt)?.trim();
        if (reason && reason.length >= 3) onReason(reason);
      }}
      className="type-link mx-auto py-2 text-danger disabled:opacity-60"
    >
      {t.cash.reverse}
    </button>
  );
}

/** "Разход в брой" (Figma 740:1351). */
export function CashExpenseScreen() {
  const { buildingId, condominiumId } = useIds();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  // The local date (toISOString would give yesterday's date after midnight in Bulgaria).
  const now = new Date();
  const today = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
  const [form, setForm] = useState({
    amount: '',
    spentOn: today,
    category: 'MAINTENANCE' as FeeCategory,
    supplier: '',
    eik: '',
    documentNo: '',
    description: '',
    noDocument: false,
    reason: '',
    phone: '',
    assembly: '',
  });
  const [document, setDocument] = useState<DocumentInfo | null>(null);
  const [checked, setChecked] = useState(false);
  // A warning the manager may confirm: the same invoice again, or more than the cash box holds.
  const [warning, setWarning] = useState<{ kind: 'duplicate' | 'lowCash'; text: string } | null>(
    null,
  );
  const [confirmed, setConfirmed] = useState({ duplicate: false, lowCash: false });
  // Without an opening balance the low-cash warning may only mean it was never entered.
  const book = useQuery({
    queryKey: [...cashKey(buildingId), 'book', condominiumId],
    queryFn: () => fetchBook(buildingId, condominiumId),
  });
  const noOpening = book.data !== undefined && book.data.openingBalance === null;
  const fileInput = useRef<HTMLInputElement>(null);
  const cents = parseEuro(form.amount);
  const set =
    (key: keyof typeof form) => (event: ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
      setForm({ ...form, [key]: event.target.value });

  const upload = useMutation({
    mutationFn: (file: File) => uploadDocument(condominiumId, file),
    onSuccess: setDocument,
  });
  const save = useMutation({
    mutationFn: (confirm: { duplicate: boolean; lowCash: boolean }) =>
      recordExpense(condominiumId, {
        amountCents: cents!,
        spentOn: form.spentOn,
        category: form.category,
        // Without a document the craftsman's name is optional.
        supplier: form.supplier.trim() || null,
        eik: form.noDocument ? null : form.eik || null,
        documentNo: form.noDocument ? null : form.documentNo || null,
        documentId: form.noDocument ? null : (document?.id ?? null),
        description: form.description,
        noDocument: form.noDocument,
        noDocumentReason: form.noDocument ? form.reason : null,
        craftsmanPhone: form.noDocument ? form.phone : null,
        assemblyDecision: form.category === 'REPAIR_FUND' ? form.assembly : null,
        confirmDuplicate: confirm.duplicate,
        confirmLowCash: confirm.lowCash,
      }),
    onSuccess: (expense) => {
      queryClient.invalidateQueries({ queryKey: financeKey(buildingId) });
      navigate(`/buildings/${buildingId}/finance/expenses/${expense.id}`, { replace: true });
    },
    onError: (error) => {
      if (error instanceof ApiRequestError && error.code === 'DUPLICATE_DOCUMENT') {
        setWarning({ kind: 'duplicate', text: error.fields._ ?? t.errors.DUPLICATE_DOCUMENT });
      } else if (error instanceof ApiRequestError && error.code === 'LOW_CASH') {
        setWarning({ kind: 'lowCash', text: error.fields._ ?? t.errors.LOW_CASH });
      }
    },
  });

  const missing = (value: string) => (checked && !value.trim() ? t.cash.required : undefined);
  const valid =
    cents !== null &&
    cents > 0 &&
    (form.noDocument || form.supplier.trim().length >= 2) &&
    form.description.trim().length >= 2 &&
    (form.noDocument ? form.reason.trim() && form.phone.trim() : document) &&
    (form.category !== 'REPAIR_FUND' || form.assembly.trim());

  function submit(event: FormEvent) {
    event.preventDefault();
    setChecked(true);
    // A new attempt (maybe with a changed amount) asks again; earlier confirmations do not carry over.
    const fresh = { duplicate: false, lowCash: false };
    setWarning(null);
    setConfirmed(fresh);
    if (valid) save.mutate(fresh);
  }

  return (
    <FinanceLayout
      buildingId={buildingId}
      title={t.cash.expenseTitle}
      back={cashPath(buildingId, condominiumId)}
    >
      <form noValidate onSubmit={submit} className="flex flex-col gap-4">
        <div className="grid grid-cols-2 gap-3">
          <TextField
            label={t.cash.amount}
            inputMode="decimal"
            placeholder="0,00"
            value={form.amount}
            onChange={set('amount')}
            error={checked && !(cents && cents > 0) ? t.finance.amountInvalid : undefined}
          />
          <TextField
            label={t.cash.date}
            type="date"
            value={form.spentOn}
            max={today}
            onChange={set('spentOn')}
          />
        </div>
        <label className="flex flex-col gap-2">
          <span className="type-label text-text">{t.cash.categoryOrFund}</span>
          <select
            value={form.category}
            onChange={set('category')}
            className="type-input h-(--control-height) rounded-md bg-surface px-4 text-text"
          >
            {CATEGORIES.map((category) => (
              <option key={category} value={category}>
                {t.finance.categories[category]}
              </option>
            ))}
          </select>
        </label>
        {form.category === 'REPAIR_FUND' && (
          <TextField
            label={t.cash.assembly}
            placeholder={t.cash.assemblyPlaceholder}
            value={form.assembly}
            onChange={set('assembly')}
            error={missing(form.assembly)}
          />
        )}
        <TextField
          label={form.noDocument ? t.cash.craftsman : t.cash.supplier}
          value={form.supplier}
          onChange={set('supplier')}
          error={form.noDocument ? undefined : missing(form.supplier)}
        />
        {!form.noDocument && (
          <div className="grid grid-cols-2 gap-3">
            <TextField
              label={t.cash.eik}
              inputMode="numeric"
              value={form.eik}
              onChange={set('eik')}
            />
            <TextField
              label={t.cash.documentNo}
              value={form.documentNo}
              onChange={set('documentNo')}
            />
          </div>
        )}
        <div>
          <div className="mb-2 flex items-center justify-between gap-3">
            <span className="type-label text-text">{t.cash.invoice}</span>
            <Checkbox
              checked={form.noDocument}
              onChange={(event) => setForm({ ...form, noDocument: event.target.checked })}
            >
              {t.cash.noDocumentCheck}
            </Checkbox>
          </div>
          {form.noDocument ? (
            <div className="flex flex-col gap-4">
              <TextField
                label={t.cash.reason}
                aria-label={t.cash.reason}
                placeholder={t.cash.reasonPlaceholder}
                value={form.reason}
                onChange={set('reason')}
                error={missing(form.reason)}
              />
              <TextField
                label={t.cash.phone}
                type="tel"
                inputMode="tel"
                value={form.phone}
                onChange={set('phone')}
                error={missing(form.phone)}
              />
              {cents !== null && cents > 10000 && (
                <p className="type-caption px-1 text-warning">{t.cash.overLimit}</p>
              )}
            </div>
          ) : (
            <>
              <input
                ref={fileInput}
                type="file"
                accept="image/jpeg,image/png,application/pdf"
                className="sr-only"
                aria-label={t.cash.invoice}
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  if (file) upload.mutate(file);
                }}
              />
              <button
                type="button"
                onClick={() => fileInput.current?.click()}
                className={`flex w-full items-center gap-3 rounded-lg bg-surface p-3 text-left ${
                  checked && !document ? 'ring-1 ring-danger' : ''
                }`}
              >
                <span
                  className="flex size-11 shrink-0 items-center justify-center rounded-md bg-action-soft text-action"
                  aria-hidden="true"
                >
                  <FileText size={22} strokeWidth={1.7} />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="type-body-strong block truncate text-text">
                    {upload.isPending
                      ? t.cash.uploading
                      : (document?.filename ?? t.cash.chooseFile)}
                  </span>
                  <span className="type-caption block text-text-muted">
                    {document
                      ? `${(document.size / 1024 / 1024).toFixed(1).replace('.', ',')} MB`
                      : t.cash.fileHint}
                  </span>
                </span>
                {document && (
                  <span className="type-caption-strong text-action">{t.cash.change}</span>
                )}
              </button>
              {upload.isError && (
                <div className="mt-2">
                  <FormMessage kind="error">{fieldErrorMessage(upload.error)}</FormMessage>
                </div>
              )}
            </>
          )}
        </div>
        <TextField
          label={t.cash.description}
          value={form.description}
          onChange={set('description')}
          error={missing(form.description)}
        />
        <p className="type-caption px-1 text-text-muted">{t.cash.visibleNote}</p>
        {warning ? (
          <div className="flex flex-col gap-3 rounded-xl bg-warning-bg p-4">
            <p className="type-body text-warning">{warning.text}</p>
            {warning.kind === 'lowCash' && noOpening && (
              <Link
                to={cashPath(buildingId, condominiumId, '/opening')}
                className="type-link text-action"
              >
                {t.cash.lowCashOpening}
              </Link>
            )}
            <Button
              variant="secondary"
              loading={save.isPending}
              onClick={() => {
                const next = { ...confirmed, [warning.kind]: true };
                setConfirmed(next);
                setWarning(null);
                save.mutate(next);
              }}
            >
              {t.cash.duplicateConfirm}
            </Button>
          </div>
        ) : (
          save.isError && <FormMessage kind="error">{fieldErrorMessage(save.error)}</FormMessage>
        )}
        <Button type="submit" loading={save.isPending || upload.isPending}>
          {t.cash.recordExpense}
        </Button>
      </form>
    </FinanceLayout>
  );
}
