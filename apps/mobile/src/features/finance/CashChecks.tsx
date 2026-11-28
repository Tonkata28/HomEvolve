import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ClipboardCheck, Plus } from 'lucide-react';
import { FormEvent, useState } from 'react';
import { businessDate } from '../../lib/business-date';
import { Button } from '../../components/Button';
import { FormMessage } from '../../components/FormMessage';
import { TextField } from '../../components/TextField';
import { fieldErrorMessage } from '../../lib/error-message';
import { locale, t } from '../../strings';
import { BottomSheet } from '../community/ui';
import { addCashCheck, fetchCashChecks } from './cash-api';
import { euro, parseEuro } from './finance-api';

/**
 * „Проверки на касата“ (ЗУЕС чл. 24, ал. 5): the controller counts the cash at least once a year and
 * reports to the general meeting. Shown under the balance in the cash book; only the controller adds.
 */
export function CashChecksSection({ condominiumId }: { condominiumId: string }) {
  const key = ['cash-checks', condominiumId];
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: key, queryFn: () => fetchCashChecks(condominiumId) });
  const [adding, setAdding] = useState(false);
  const data = query.data;
  if (!data) return null;
  const last = data.checks[0];
  return (
    <section className="rounded-xl bg-surface p-4">
      <div className="flex items-center justify-between gap-3">
        <h2 className="type-title-3 text-text">{t.cash.checksTitle}</h2>
        {data.canCheck && (
          <button
            type="button"
            onClick={() => setAdding(true)}
            className="type-caption-strong inline-flex items-center gap-1.5 text-action"
          >
            <Plus size={16} aria-hidden="true" />
            {t.cash.newCheck}
          </button>
        )}
      </div>
      <p className="type-caption mt-1 text-text-muted">{t.cash.checksHint}</p>
      {!last ? (
        <p className="type-caption mt-3 text-warning">{t.cash.noChecks}</p>
      ) : (
        <ul className="mt-3 flex flex-col divide-y divide-border">
          {data.checks.map((c) => (
            <li key={c.id} className="flex gap-3 py-2.5">
              <ClipboardCheck
                size={20}
                className={`mt-0.5 shrink-0 ${c.result === 'OK' ? 'text-success' : 'text-danger'}`}
                aria-hidden="true"
              />
              <span className="min-w-0 flex-1">
                <span className="type-body-strong block text-text">
                  {new Date(c.checkedOn).toLocaleDateString(locale)} ·{' '}
                  {t.cash.checkResult[c.result]}
                </span>
                <span className="type-caption block text-text-muted">
                  {t.cash.checkNumbers(
                    euro(c.countedCents),
                    euro(c.bookCents),
                    euro(c.differenceCents),
                  )}
                </span>
                {c.findings && (
                  <span className="type-caption mt-1 block text-text">{c.findings}</span>
                )}
                <span className="type-caption block text-text-muted">{c.authorName}</span>
              </span>
            </li>
          ))}
        </ul>
      )}
      {adding && (
        <CheckSheet
          condominiumId={condominiumId}
          bookCents={data.bookCents}
          onClose={() => setAdding(false)}
          onSaved={() => void queryClient.invalidateQueries({ queryKey: key })}
        />
      )}
    </section>
  );
}

function CheckSheet({
  condominiumId,
  bookCents,
  onClose,
  onSaved,
}: {
  condominiumId: string;
  bookCents: number;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [day, setDay] = useState(() => businessDate());
  const [counted, setCounted] = useState('');
  const [result, setResult] = useState<'OK' | 'VIOLATION'>('OK');
  const [findings, setFindings] = useState('');
  const cents = parseEuro(counted);
  const save = useMutation({
    mutationFn: () =>
      addCashCheck(condominiumId, {
        checkedOn: day,
        countedCents: cents ?? 0,
        result,
        findings: findings.trim() || null,
      }),
    onSuccess: () => {
      onSaved();
      onClose();
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (cents != null) save.mutate();
  };
  return (
    <BottomSheet label={t.cash.newCheck} onClose={onClose}>
      <form
        onSubmit={submit}
        className="-mx-1 flex max-h-[78dvh] flex-col gap-4 overflow-y-auto px-1"
      >
        <h2 className="type-title-3 text-text">{t.cash.newCheck}</h2>
        <p className="type-caption text-text-muted">{t.cash.bookNow(euro(bookCents))}</p>
        <TextField
          label={t.cash.checkDate}
          type="date"
          value={day}
          onCard
          onChange={(e) => setDay(e.target.value)}
        />
        <TextField
          label={t.cash.counted}
          inputMode="decimal"
          placeholder="0,00"
          value={counted}
          onCard
          onChange={(e) => setCounted(e.target.value)}
          error={counted && cents == null ? t.finance.amountInvalid : undefined}
        />
        <fieldset className="flex gap-2">
          <legend className="type-label mb-2 text-text">{t.cash.checkOutcome}</legend>
          {(['OK', 'VIOLATION'] as const).map((value) => (
            <button
              key={value}
              type="button"
              aria-pressed={result === value}
              onClick={() => setResult(value)}
              className={`type-caption-strong h-10 flex-1 rounded-pill ${result === value ? 'bg-action text-action-text' : 'bg-action-soft text-action'}`}
            >
              {t.cash.checkResult[value]}
            </button>
          ))}
        </fieldset>
        <TextField
          label={result === 'VIOLATION' ? t.cash.findingsRequired : t.cash.findings}
          value={findings}
          maxLength={3000}
          required={result === 'VIOLATION'}
          onCard
          onChange={(e) => setFindings(e.target.value)}
        />
        {save.isError && <FormMessage kind="error">{fieldErrorMessage(save.error)}</FormMessage>}
        <Button type="submit" size="regular" loading={save.isPending}>
          {t.finance.save}
        </Button>
      </form>
    </BottomSheet>
  );
}
