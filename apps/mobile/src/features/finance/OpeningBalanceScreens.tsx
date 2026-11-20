import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { FormEvent, useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router';
import { Button } from '../../components/Button';
import { FormMessage } from '../../components/FormMessage';
import { TextField } from '../../components/TextField';
import { errorMessage, fieldErrorMessage } from '../../lib/error-message';
import { t } from '../../strings/bg';
import { CashFund, fetchOpeningBalance, recordOpeningBalance, reverseRecord } from './cash-api';
import { ReverseButton } from './CashScreens';
import { euro, financeKey, parseEuro } from './finance-api';
import { FinanceLayout, InfoRow } from './FinanceLayout';

const FUNDS: CashFund[] = ['MAINTENANCE', 'REPAIR'];

const bookPath = (buildingId: string, condominiumId: string) =>
  `/buildings/${buildingId}/finance/cash?condominium=${condominiumId}`;

/** Today in the phone's time zone (toISOString would give yesterday after midnight in Bulgaria). */
export function localToday(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
}

const longDate = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString('bg-BG');

/** "Начална наличност": the cash in the box on the day the manager starts keeping the book here. */
export function OpeningBalanceScreen() {
  const { buildingId = '' } = useParams();
  const [params] = useSearchParams();
  const condominiumId = params.get('condominium') ?? '';
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const today = localToday();
  const [form, setForm] = useState({
    amount: '',
    asOf: today,
    fund: 'MAINTENANCE' as CashFund,
    note: '',
  });
  const [checked, setChecked] = useState(false);
  const cents = parseEuro(form.amount);
  const valid = cents !== null && cents > 0 && Boolean(form.asOf) && form.asOf <= today;

  const save = useMutation({
    mutationFn: () =>
      recordOpeningBalance(condominiumId, {
        amountCents: cents!,
        asOf: form.asOf,
        fund: form.fund,
        note: form.note.trim() || null,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: financeKey(buildingId) });
      navigate(bookPath(buildingId, condominiumId), { replace: true });
    },
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    setChecked(true);
    if (valid) save.mutate();
  }

  return (
    <FinanceLayout
      buildingId={buildingId}
      title={t.cash.openingTitle}
      back={bookPath(buildingId, condominiumId)}
    >
      <form noValidate onSubmit={submit} className="flex flex-col gap-4">
        <p className="type-body text-text-muted">{t.cash.openingIntro}</p>
        <div className="grid grid-cols-2 gap-3">
          <TextField
            label={t.cash.openingAmount}
            inputMode="decimal"
            placeholder="0,00"
            value={form.amount}
            onChange={(event) => setForm({ ...form, amount: event.target.value })}
            error={checked && !(cents && cents > 0) ? t.finance.amountInvalid : undefined}
          />
          <TextField
            label={t.cash.openingDate}
            type="date"
            value={form.asOf}
            max={today}
            onChange={(event) => setForm({ ...form, asOf: event.target.value })}
          />
        </div>
        <fieldset className="flex flex-col gap-2">
          <legend className="type-label mb-2 text-text">{t.cash.openingFund}</legend>
          <div className="grid grid-cols-2 gap-2.5">
            {FUNDS.map((fund) => (
              <button
                key={fund}
                type="button"
                aria-pressed={form.fund === fund}
                onClick={() => setForm({ ...form, fund })}
                className={`type-caption-strong h-10 truncate rounded-pill px-3 ${
                  form.fund === fund ? 'bg-action text-action-text' : 'bg-surface text-text'
                }`}
              >
                {t.finance.funds[fund]}
              </button>
            ))}
          </div>
        </fieldset>
        <TextField
          label={t.cash.openingNote}
          placeholder={t.cash.openingNotePlaceholder}
          maxLength={300}
          value={form.note}
          onChange={(event) => setForm({ ...form, note: event.target.value })}
        />
        <p className="type-caption px-1 text-text-muted">{t.cash.neverDeleted}</p>
        {save.isError && <FormMessage kind="error">{fieldErrorMessage(save.error)}</FormMessage>}
        <Button type="submit" loading={save.isPending}>
          {t.cash.openingSave}
        </Button>
      </form>
    </FinanceLayout>
  );
}

/** The opening balance opened from the book: what was entered, by whom, and "Сторнирай". */
export function OpeningBalanceDetailScreen() {
  const { buildingId = '', openingId = '' } = useParams();
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey: [...financeKey(buildingId), 'opening', openingId],
    queryFn: () => fetchOpeningBalance(openingId),
  });
  const reverse = useMutation({
    mutationFn: (reason: string) => reverseRecord({ openingBalanceId: openingId }, reason),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: financeKey(buildingId) }),
  });
  const opening = query.data;

  return (
    <FinanceLayout
      buildingId={buildingId}
      title={t.cash.openingTitle}
      back={
        opening ? bookPath(buildingId, opening.condominiumId) : `/buildings/${buildingId}/finance`
      }
    >
      {query.isError && <FormMessage kind="error">{errorMessage(query.error)}</FormMessage>}
      {opening && (
        <div className="flex flex-col gap-3">
          <section className="rounded-xl bg-surface p-4">
            <p className="type-caption text-text-muted">{t.cash.openingRows.amount}</p>
            <p
              className={`type-display mt-1 ${opening.reversedReason ? 'text-text-muted line-through' : 'text-success'}`}
            >
              {euro(opening.amountCents)}
            </p>
          </section>
          <dl className="rounded-xl bg-surface p-4">
            <InfoRow label={t.cash.openingRows.asOf}>{longDate(opening.asOf)}</InfoRow>
            <InfoRow label={t.cash.openingRows.fund}>{t.finance.funds[opening.fund]}</InfoRow>
            {opening.note && <InfoRow label={t.cash.openingRows.note}>{opening.note}</InfoRow>}
            <InfoRow label={t.cash.openingRows.createdBy}>
              {opening.createdBy} · {new Date(opening.createdAt).toLocaleDateString('bg-BG')}
            </InfoRow>
          </dl>
          {opening.reversedReason && (
            <FormMessage kind="error">{t.cash.openingReversed(opening.reversedReason)}</FormMessage>
          )}
          {reverse.isError && (
            <FormMessage kind="error">{fieldErrorMessage(reverse.error)}</FormMessage>
          )}
          {opening.canReverse && (
            <ReverseButton
              pending={reverse.isPending}
              onReason={(reason) => reverse.mutate(reason)}
            />
          )}
        </div>
      )}
    </FinanceLayout>
  );
}
