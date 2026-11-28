import { useMutation, useQuery } from '@tanstack/react-query';
import { AlertCircle, Check, ChevronLeft } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router';
import { BuildingHeader } from '../../components/BuildingHeader';
import { Button } from '../../components/Button';
import { FormMessage } from '../../components/FormMessage';
import { PhotoBand } from '../../components/PhotoBand';
import { errorMessage } from '../../lib/error-message';
import { t } from '../../strings';
import { fetchHome, homeKey } from '../home/home-api';
import {
  dayMonth,
  euro,
  fetchMyFinance,
  fetchPayment,
  financeKey,
  FinanceMonth,
  monthName,
  startPayment,
} from './finance-api';

/**
 * "Плащане" (Figma 715:4653 everything selected, 716:4856 partly, 722:6781 failed).
 * The newest month is shown item by item; older months are paid as a whole.
 * The button opens Stripe's payment page; card details never pass through our app.
 */
export function PayScreen() {
  const { buildingId = '' } = useParams();
  const [params] = useSearchParams();
  const home = useQuery({ queryKey: homeKey(buildingId), queryFn: () => fetchHome(buildingId) });
  const finance = useQuery({
    queryKey: [...financeKey(buildingId), 'me'],
    queryFn: () => fetchMyFinance(buildingId),
  });
  const unit =
    finance.data?.units.find((u) => u.unitId === params.get('unit')) ?? finance.data?.units[0];
  const months = useMemo(() => unit?.months.filter((m) => m.dueCents > 0) ?? [], [unit]);
  const [selected, setSelected] = useState<Set<string> | null>(null);
  const failed = params.get('failed') === '1';

  // Everything due is selected at first.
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

  const pay = useMutation({
    mutationFn: () => startPayment(unit!.unitId, [...chosen]),
    // Leaves the app for Stripe's page; Stripe sends the person back to /payments/<id>.
    onSuccess: ({ checkoutUrl }) => window.location.assign(checkoutUrl),
  });

  function toggle(ids: string[], on: boolean) {
    const next = new Set(chosen);
    ids.forEach((id) => (on ? next.add(id) : next.delete(id)));
    setSelected(next);
  }

  return (
    <div className="app-column flex flex-col">
      <PhotoBand />
      <main className="relative flex flex-1 flex-col px-[18px] pt-[max(24px,calc(env(safe-area-inset-top)+12px))] pb-[calc(200px+env(safe-area-inset-bottom))]">
        <BuildingHeader
          building={home.data?.building}
          pathFor={(id) => `/buildings/${id}/finance`}
        />
        <Link
          to={`/buildings/${buildingId}/finance`}
          className="mt-5 mb-3 flex items-center gap-2 text-action"
        >
          <ChevronLeft size={24} strokeWidth={2} aria-hidden="true" />
          <h1 className="type-title-2">{t.finance.payment}</h1>
        </Link>
        {finance.isPending && <p className="type-body text-text-muted">{t.common.loading}</p>}
        {finance.isError && <FormMessage kind="error">{errorMessage(finance.error)}</FormMessage>}
        <div className="flex flex-col gap-3.5">
          {months.map((month, index) =>
            index === 0 ? (
              <ItemizedMonth key={month.period} month={month} chosen={chosen} onToggle={toggle} />
            ) : (
              <WholeMonth key={month.period} month={month} chosen={chosen} onToggle={toggle} />
            ),
          )}
          {failed && (
            <div role="alert" className="flex gap-3 rounded-xl bg-danger-bg p-4">
              <AlertCircle size={22} className="shrink-0 text-danger" aria-hidden="true" />
              <div>
                <p className="type-body-strong text-text">{t.finance.failedTitle}</p>
                <p className="type-caption mt-1 text-text-muted">{t.finance.failedText}</p>
              </div>
            </div>
          )}
          {pay.isError && <FormMessage kind="error">{errorMessage(pay.error)}</FormMessage>}
          {finance.data?.testPayments && (
            <div className="rounded-lg bg-warning-bg px-4 py-3 text-warning">
              <p className="type-caption-strong">{t.finance.testTitle}</p>
              <p className="type-caption mt-1">{t.finance.testCard}</p>
            </div>
          )}
          <p className="type-caption px-1 text-text-muted">{t.finance.providerNote}</p>
        </div>
      </main>

      {unit && months.length > 0 && (
        <div className="fixed inset-x-0 bottom-0 z-30 mx-auto max-w-(--app-max-width) rounded-t-xl bg-surface px-6 pt-5 pb-[max(20px,env(safe-area-inset-bottom))] shadow-bottom-bar">
          <p className="type-caption text-text-muted">{t.finance.selected}</p>
          <div className="mt-1 flex items-baseline justify-between gap-3">
            <p className="type-display text-action">{euro(total)}</p>
            <p className="type-caption text-text-muted">
              {total === all
                ? t.finance.itemsMonths(chosen.size, monthCount)
                : t.finance.remaining(euro(all - total))}
            </p>
          </div>
          <Button
            className="mt-4"
            disabled={total === 0}
            loading={pay.isPending}
            onClick={() => pay.mutate()}
          >
            {total === 0 ? t.finance.nothingSelected : t.finance.pay(euro(total))}
          </Button>
        </div>
      )}
    </div>
  );
}

export type Toggle = (ids: string[], on: boolean) => void;

export function ItemizedMonth({
  month,
  chosen,
  onToggle,
}: {
  month: FinanceMonth;
  chosen: Set<string>;
  onToggle: Toggle;
}) {
  const items = month.items.filter((i) => i.dueCents > 0);
  const ids = items.map((i) => i.id);
  const all = ids.every((id) => chosen.has(id));
  return (
    <section className="rounded-xl bg-surface px-4 py-2">
      <Line
        checked={all}
        mixed={!all && ids.some((id) => chosen.has(id))}
        onChange={(on) => onToggle(ids, on)}
        label={t.finance.monthDue(monthName(month.period, true), dayMonth(month.dueDate))}
        amount={euro(month.dueCents)}
        strong
        danger={month.overdue}
      />
      <div className="border-t border-border">
        {items.map((item) => (
          <Line
            key={item.id}
            checked={chosen.has(item.id)}
            onChange={(on) => onToggle([item.id], on)}
            label={t.finance.categories[item.category]}
            amount={euro(item.dueCents)}
          />
        ))}
      </div>
    </section>
  );
}

export function WholeMonth({
  month,
  chosen,
  onToggle,
}: {
  month: FinanceMonth;
  chosen: Set<string>;
  onToggle: Toggle;
}) {
  const ids = month.items.filter((i) => i.dueCents > 0).map((i) => i.id);
  return (
    <section className="rounded-xl bg-surface px-4 py-2">
      <Line
        checked={ids.every((id) => chosen.has(id))}
        onChange={(on) => onToggle(ids, on)}
        label={t.finance.remainder(monthName(month.period, true))}
        note={month.overdue ? t.finance.overdueFrom(dayMonth(month.dueDate)) : undefined}
        amount={euro(month.dueCents)}
        strong
        danger={month.overdue}
      />
    </section>
  );
}

/** One row with a 22 px checkbox (the design's checked, empty and "part of the month" states). */
function Line({
  checked,
  mixed = false,
  onChange,
  label,
  note,
  amount,
  strong = false,
  danger = false,
}: {
  checked: boolean;
  mixed?: boolean;
  onChange: (on: boolean) => void;
  label: string;
  note?: string;
  amount: string;
  strong?: boolean;
  danger?: boolean;
}) {
  return (
    <label className="flex cursor-pointer items-center gap-3 py-3">
      <span className="relative size-[22px] shrink-0">
        <input
          type="checkbox"
          checked={checked}
          ref={(el) => {
            if (el) el.indeterminate = mixed;
          }}
          onChange={(event) => onChange(event.target.checked)}
          className="peer size-full cursor-pointer appearance-none rounded-xs border-[1.5px] border-border-strong bg-surface checked:border-action checked:bg-action"
        />
        <Check
          aria-hidden="true"
          size={16}
          strokeWidth={3}
          className="pointer-events-none absolute inset-0 m-auto hidden text-action-text peer-checked:block"
        />
      </span>
      <span className="min-w-0 flex-1">
        <span className={`${strong ? 'type-body-strong' : 'type-body'} block text-text`}>
          {label}
        </span>
        {note && <span className="type-caption block text-danger">{note}</span>}
      </span>
      <span
        className={`${strong ? 'type-body-strong' : 'type-body'} ${danger ? 'text-danger' : 'text-text'}`}
      >
        {amount}
      </span>
    </label>
  );
}

/**
 * Stripe sends the person back here (/payments/<id>). We ask the server, which asks Stripe,
 * until the payment is confirmed or failed, then go back to the finance tab.
 */
export function PaymentReturnScreen() {
  const { paymentId = '' } = useParams();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const cancelled = params.get('cancelled') === '1';
  const [tries, setTries] = useState(0);
  const query = useQuery({
    queryKey: ['payment', paymentId],
    queryFn: () => fetchPayment(paymentId),
    refetchInterval: (q) =>
      q.state.data?.status === 'CREATED' && !cancelled && tries < 20 ? 1500 : false,
  });
  const payment = query.data;

  useEffect(() => {
    if (!payment) return;
    const finance = `/buildings/${payment.buildingId}/finance`;
    if (payment.status === 'CONFIRMED') {
      navigate(finance, { replace: true, state: { paid: payment.amountCents } });
    } else if (payment.status === 'FAILED' || cancelled) {
      navigate(`${finance}/pay?unit=${payment.unitId}&failed=1`, { replace: true });
    } else {
      setTries((n) => n + 1);
    }
  }, [payment, cancelled, navigate, query.dataUpdatedAt]);

  const waiting = !payment || (payment.status === 'CREATED' && tries < 20);
  return (
    <div className="app-column flex flex-col">
      <PhotoBand />
      <main className="flex flex-1 flex-col items-center justify-center gap-5 px-6 text-center">
        {query.isError ? (
          <FormMessage kind="error">{errorMessage(query.error)}</FormMessage>
        ) : waiting ? (
          <p role="status" className="type-body text-text-muted">
            {t.finance.checking}
          </p>
        ) : (
          <>
            <p className="type-body text-text">{t.finance.stillProcessing}</p>
            <Link to={`/buildings/${payment!.buildingId}/finance`} className="w-full">
              <Button tabIndex={-1}>{t.finance.toFinance}</Button>
            </Link>
          </>
        )}
      </main>
    </div>
  );
}
