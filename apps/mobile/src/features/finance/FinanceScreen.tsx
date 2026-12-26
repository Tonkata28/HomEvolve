import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Banknote, ChevronDown, ChevronRight, Minus, Plus, ReceiptText } from 'lucide-react';
import { ReactNode, useState } from 'react';
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router';
import { BottomNav } from '../../components/BottomNav';
import { BuildingHeader, ViewTabs } from '../../components/BuildingHeader';
import { Button } from '../../components/Button';
import { FormMessage } from '../../components/FormMessage';
import { PhotoBand } from '../../components/PhotoBand';
import { Skeleton } from '../../components/Skeleton';
import { errorMessage } from '../../lib/error-message';
import { t } from '../../strings';
import { fetchHome, homeKey } from '../home/home-api';
import { AwaitingCard } from './ExpenseScreens';
import {
  currentMonth,
  dayMonth,
  daysLate,
  euro,
  euroShort,
  fetchManagement,
  fetchMyFinance,
  financeKey,
  generateMonth,
  ManagementFinance,
  monthName,
  PaymentRow,
  remindedToday,
  remindUnit,
  percent,
  UnitFinance,
} from './finance-api';
import { FeeChart } from './FeeChart';

/**
 * The "Финанси" tab of a building (Figma 706:2408 personal, 740:1204 management).
 * Personal: what I owe for my apartments and the pay button. Management: what the building collected.
 */
export function FinanceScreen() {
  const { buildingId = '' } = useParams();
  const [params, setParams] = useSearchParams();
  const home = useQuery({ queryKey: homeKey(buildingId), queryFn: () => fetchHome(buildingId) });
  const data = home.data;
  const hasPersonal = Boolean(data?.roles.some((role) => role.kind !== 'MANAGER'));
  const hasManagement = Boolean(data?.management);
  // The view lives in the address, so coming back from a sub-screen keeps it.
  const requested = params.get('view');
  const view =
    requested === 'management' && hasManagement
      ? 'management'
      : hasPersonal
        ? 'personal'
        : 'management';

  return (
    <div className="app-column app-wide flex flex-col">
      <PhotoBand />
      <main className="relative flex flex-1 flex-col px-[18px] pt-[max(24px,calc(env(safe-area-inset-top)+12px))] pb-[calc(120px+env(safe-area-inset-bottom))]">
        <BuildingHeader building={data?.building} pathFor={(id) => `/buildings/${id}/finance`} />
        {home.isPending && <Skeleton className="mt-6" />}
        {home.isError && (
          <div className="mt-6">
            <FormMessage kind="error">{errorMessage(home.error)}</FormMessage>
          </div>
        )}
        {data && (
          <>
            {hasPersonal && hasManagement && (
              <ViewTabs
                value={view}
                onChange={(value) => setParams({ view: value }, { replace: true })}
              />
            )}
            <div className="mt-4">
              <AwaitingCard buildingId={buildingId} />
            </div>
            {view === 'personal' ? (
              <PersonalFinance buildingId={buildingId} />
            ) : (
              <ManagementFinanceView buildingId={buildingId} />
            )}
          </>
        )}
      </main>
      <BottomNav buildingId={buildingId} active="finance" />
    </div>
  );
}

function PersonalFinance({ buildingId }: { buildingId: string }) {
  const location = useLocation();
  const finance = useQuery({
    queryKey: [...financeKey(buildingId), 'me'],
    queryFn: () => fetchMyFinance(buildingId),
  });
  const [unitId, setUnitId] = useState<string | null>(null);
  const units = finance.data?.units ?? [];
  const unit = units.find((u) => u.unitId === unitId) ?? units[0];
  // Set by the payment screen after Stripe confirmed the payment.
  const paidCents = (location.state as { paid?: number } | null)?.paid;

  return (
    <>
      <TitleRow
        title={t.finance.myFinances}
        link={
          unit
            ? {
                to: `/buildings/${buildingId}/finance/reports?condominium=${unit.condominiumId}`,
                label: t.finance.reports,
              }
            : undefined
        }
      />
      {finance.isPending && <Skeleton />}
      {finance.isError && <FormMessage kind="error">{errorMessage(finance.error)}</FormMessage>}
      {/* With one apartment there are no chips, so its label says which one this is: a manager
          of entrance Б who lives in entrance А must see that these are entrance А's fees. */}
      {units.length === 1 && unit && (
        <p className="type-caption-strong mb-3 text-text-muted">{unit.unitLabel}</p>
      )}
      {units.length > 1 && (
        <div className="mb-3 flex flex-wrap gap-2">
          {units.map((u) => (
            <button
              key={u.unitId}
              type="button"
              aria-pressed={u.unitId === unit?.unitId}
              onClick={() => setUnitId(u.unitId)}
              className={`type-caption-strong h-8 rounded-pill px-3 ${u.unitId === unit?.unitId ? 'bg-action text-action-text' : 'bg-surface text-action'}`}
            >
              {u.unitLabel}
            </button>
          ))}
        </div>
      )}
      {unit && (
        <div className="cards flex flex-col gap-3.5">
          {paidCents ? (
            <div className="cards-full">
              <FormMessage kind="success">{t.finance.paidNow(euro(paidCents))}</FormMessage>
            </div>
          ) : null}
          {unit.history.some((m) => m.chargedCents > 0) && (
            <FeeChart history={unit.history} unitLabel={unit.unitLabel} />
          )}
          <DueCard buildingId={buildingId} unit={unit} />
          {unit.collection.totalUnits > 0 && unit.months.length > 0 && (
            <CollectionCard paid={unit.collection.paidUnits} total={unit.collection.totalUnits} />
          )}
          <PaymentsCard unit={unit} />
        </div>
      )}
    </>
  );
}

/** „Плащания и разписки“: folded to the last payment; opens to the list (card and cash). */
function PaymentsCard({ unit }: { unit: UnitFinance }) {
  const [open, setOpen] = useState(false);
  const rows = unit.payments ?? [];
  const summary = unit.lastPayment
    ? t.finance.lastPayment(
        euro(unit.lastPayment.amountCents),
        dayMonth(unit.lastPayment.confirmedAt.slice(0, 10)),
      )
    : t.finance.noPayments;
  return (
    <section className="rounded-xl bg-surface">
      <button
        type="button"
        aria-expanded={open}
        disabled={rows.length === 0}
        onClick={() => setOpen(!open)}
        className="flex w-full items-center gap-3.5 p-4 text-left"
      >
        <span
          className="flex size-11 shrink-0 items-center justify-center rounded-md bg-action-soft text-action"
          aria-hidden="true"
        >
          <ReceiptText size={22} strokeWidth={1.7} />
        </span>
        <span className="min-w-0 flex-1">
          <span className="type-body-strong block text-text">{t.finance.payments}</span>
          <span className="type-caption block text-text-muted">{summary}</span>
        </span>
        {rows.length > 0 && (
          <ChevronDown
            size={20}
            aria-hidden="true"
            className={`shrink-0 text-text-muted transition-transform ${open ? 'rotate-180' : ''}`}
          />
        )}
      </button>
      {open && (
        <ul className="border-t border-border px-4 pb-2">
          {rows.map((row) => (
            <PaymentLine key={row.id} row={row} />
          ))}
        </ul>
      )}
    </section>
  );
}

function PaymentLine({ row }: { row: PaymentRow }) {
  const months = row.periods.map((p) => monthName(p)).join(', ');
  return (
    <li className="flex items-start justify-between gap-3 border-b border-border py-3 last:border-b-0">
      <span className="min-w-0">
        <span className="type-body block text-text">{dayMonth(row.confirmedAt.slice(0, 10))}</span>
        <span className="type-caption block text-text-muted">
          {row.method === 'CASH' ? t.finance.paidInCash : t.finance.paidByCard}
          {months && ` · ${t.finance.paymentFor(months)}`}
        </span>
      </span>
      <span className="type-body-strong shrink-0 text-text">{euro(row.amountCents)}</span>
    </li>
  );
}

/** The big card: what is due, item by item, and the pay button; or "Всичко е платено". */
function DueCard({ buildingId, unit }: { buildingId: string; unit: UnitFinance }) {
  const navigate = useNavigate();
  const thisMonth = currentMonth();
  const current = unit.months.find((m) => m.period === thisMonth);
  // As in the design, the breakdown is folded away under „Виж разбивката“.
  const [open, setOpen] = useState(false);
  const others = unit.months.filter((m) => m.period !== thisMonth && m.dueCents > 0);
  // Months come newest first; the lateness that matters is the oldest unpaid due date.
  const oldestOverdue = unit.months.filter((m) => m.overdue && m.dueCents > 0).at(-1);

  if (unit.months.length === 0) {
    return (
      <section className="rounded-xl bg-surface p-4">
        <h2 className="type-title-2 text-text">{t.finance.noCharges}</h2>
        <p className="type-body mt-2 text-text-muted">
          {t.finance.noChargesHintFor(unit.unitLabel)}
        </p>
      </section>
    );
  }

  if (unit.dueCents === 0 && current) {
    const total = current.items.reduce((sum, item) => sum + item.amountCents, 0);
    const next = new Date(new Date().getFullYear(), new Date().getMonth() + 1, 1);
    return (
      <section className="rounded-xl bg-surface p-4">
        <p className="type-caption text-text-muted">{monthName(current.period, true)}</p>
        <h2 className="type-display mt-1 text-text">{t.finance.allPaid}</h2>
        <p className="type-caption-strong mt-4 text-action">
          {t.finance.paidFor(euro(total), monthName(current.period))}
        </p>
        <Items
          items={current.items.map((item) => ({
            label: t.finance.categories[item.category],
            cents: item.amountCents,
          }))}
        />
        {unit.mySide && (
          <p className="type-caption-strong mt-2">
            <PayersLink buildingId={buildingId} unit={unit} />
          </p>
        )}
        <p className="type-caption mt-4 text-center text-text-muted">
          {t.finance.nextCharge(`${next.getDate()} ${t.home.months[next.getMonth()]}`)}
        </p>
      </section>
    );
  }

  return (
    <section className="rounded-xl bg-surface p-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="type-caption text-text-muted">{t.finance.toPay}</p>
          <p className="type-display mt-1 text-text">{euro(unit.dueCents)}</p>
          {unit.mySide && (
            <p className="type-caption-strong mt-1 text-action">
              {t.finance.myShare(euro(unit.myDueCents ?? 0))} ·{' '}
              <PayersLink buildingId={buildingId} unit={unit} />
            </p>
          )}
        </div>
        {oldestOverdue && (
          <span className="type-caption-strong mt-5 rounded-pill bg-danger-bg px-3 py-1 text-danger">
            {t.finance.lateDays(daysLate(oldestOverdue.dueDate))}
          </span>
        )}
      </div>
      <div className="mt-4 flex items-center justify-between gap-3">
        {current && current.dueCents > 0 ? (
          <p className="type-caption-strong text-action">
            {t.finance.monthDue(monthName(current.period, true), dayMonth(current.dueDate))}
          </p>
        ) : (
          <span />
        )}
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
          className="type-caption-strong flex items-center gap-1 text-action"
        >
          {t.finance.breakdown}
          <ChevronDown
            size={16}
            aria-hidden="true"
            className={`transition-transform ${open ? 'rotate-180' : ''}`}
          />
        </button>
      </div>
      {open && current && current.dueCents > 0 && (
        <Items
          items={current.items
            .filter((item) => item.dueCents > 0)
            .map((item) => ({
              label: item.payer
                ? `${t.finance.categories[item.category]} · ${t.finance.payerShort[item.payer]}`
                : t.finance.categories[item.category],
              cents: item.dueCents,
            }))}
        />
      )}

      {open &&
        others.map((month) => (
          <div
            key={month.period}
            className={`type-body-strong mt-3 flex justify-between ${month.overdue ? 'text-danger' : 'text-text'}`}
          >
            <span>
              {month.overdue
                ? t.finance.overdueSince(monthName(month.period))
                : t.finance.monthDue(monthName(month.period, true), dayMonth(month.dueDate))}
            </span>
            <span>{euro(month.dueCents)}</span>
          </div>
        ))}
      <Button
        className="mt-5"
        onClick={() => navigate(`/buildings/${buildingId}/finance/pay?unit=${unit.unitId}`)}
      >
        {t.finance.pay(euro(unit.dueCents))}
      </Button>
    </section>
  );
}

/** To „Кой какво плаща“ of a rented unit: the owner sets it, the tenant reads it. */
function PayersLink({ buildingId, unit }: { buildingId: string; unit: UnitFinance }) {
  return (
    <Link
      to={`/buildings/${buildingId}/finance/payers?unit=${unit.unitId}`}
      className="text-action underline"
    >
      {t.finance.payersLink}
    </Link>
  );
}

function Items({ items }: { items: { label: string; cents: number }[] }) {
  return (
    <ul className="mt-2">
      {items.map((item) => (
        <li key={item.label} className="type-body flex justify-between py-1.5 text-text">
          <span>{item.label}</span>
          <span>{euro(item.cents)}</span>
        </li>
      ))}
    </ul>
  );
}

function CollectionCard({ paid, total }: { paid: number; total: number }) {
  const value = percent(paid, total);
  return (
    <section className="rounded-xl bg-action-soft p-4">
      <p className="type-caption text-text-muted">{t.finance.buildingThisMonth}</p>
      <div className="mt-1 flex justify-between">
        <span className="type-body-strong text-action">{t.finance.unitsPaid(paid, total)}</span>
        <span className="type-body-strong text-action">{value}%</span>
      </div>
      <Progress value={value} />
    </section>
  );
}

function Progress({ value }: { value: number }) {
  return (
    <div
      className="mt-2 h-2 rounded-pill bg-surface"
      role="progressbar"
      aria-valuenow={value}
      aria-valuemin={0}
      aria-valuemax={100}
    >
      <div className="h-full rounded-pill bg-action" style={{ width: `${value}%` }} />
    </div>
  );
}

function TitleRow({ title, link }: { title: string; link?: { to: string; label: string } }) {
  return (
    <div className="mt-4 mb-3 flex items-center justify-between gap-3">
      <h1 className="type-title-2 text-action">{title}</h1>
      {link && (
        <Link
          to={link.to}
          className="type-caption-strong flex h-8 shrink-0 items-center gap-1 rounded-pill bg-surface pr-2 pl-3.5 whitespace-nowrap text-action"
        >
          {link.label}
          <ChevronRight size={16} strokeWidth={2} aria-hidden="true" />
        </Link>
      )}
    </div>
  );
}

function ManagementFinanceView({ buildingId }: { buildingId: string }) {
  const [condominiumId, setCondominiumId] = useState<string | undefined>();
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey: [...financeKey(buildingId), 'manage', condominiumId],
    queryFn: () => fetchManagement(buildingId, condominiumId),
  });
  const data = query.data;
  const generate = useMutation({
    mutationFn: (summary: ManagementFinance) =>
      generateMonth(summary.condominiumId, summary.nextMonth),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: financeKey(buildingId) }),
  });

  if (query.isPending) return <Skeleton className="mt-6" />;
  if (!data) return <FormMessage kind="error">{errorMessage(query.error)}</FormMessage>;

  const base = `/buildings/${buildingId}/finance`;
  const condo = `condominium=${data.condominiumId}`;
  const month = monthName(data.period);
  const value = percent(data.collectedCents, data.chargedCents);
  const unpaidTotal = data.unpaid.reduce((sum, unit) => sum + unit.dueCents, 0);

  return (
    <>
      <TitleRow
        title={t.finance.financeOf(monthName(data.period, true))}
        link={{ to: `${base}/history?${condo}`, label: t.finance.fundsAndHistory }}
      />
      {data.condominiums.length > 1 && (
        <div className="mb-3 flex flex-wrap gap-2">
          {data.condominiums.map((c) => (
            <button
              key={c.id}
              type="button"
              aria-pressed={c.id === data.condominiumId}
              onClick={() => setCondominiumId(c.id)}
              className={`type-caption-strong h-8 rounded-pill px-3 ${c.id === data.condominiumId ? 'bg-action text-action-text' : 'bg-surface text-action'}`}
            >
              {c.label}
            </button>
          ))}
        </div>
      )}
      <div className="cards flex flex-col gap-3.5">
        {data.chargedCents === 0 ? (
          <section className="rounded-xl bg-surface p-4">
            <h2 className="type-title-2 text-text">
              {data.hasRules ? t.finance.noCharges : t.finance.noRules}
            </h2>
            <p className="type-body mt-2 text-text-muted">{t.finance.noRulesHint}</p>
            <Link to={`${base}/rules?${condo}`} className="mt-4 block">
              <Button tabIndex={-1}>{t.finance.setRules}</Button>
            </Link>
          </section>
        ) : (
          <section className="rounded-xl bg-surface p-4">
            <p className="type-caption text-text-muted">{t.finance.collectedFor(month)}</p>
            <div className="mt-1 flex items-center justify-between gap-3">
              <p className="type-display text-action">
                {euroShort(data.collectedCents).replace(' €', '')} / {euroShort(data.chargedCents)}
              </p>
              <span className="type-caption-strong rounded-pill bg-action-soft px-3 py-1 text-action">
                {value}%
              </span>
            </div>
            <div className="mt-3">
              <Progress value={value} />
            </div>
            <p className="type-caption mt-2 text-text-muted">
              {t.finance.paidAndDue(
                data.paidUnits,
                data.totalUnits,
                data.dueDate ? dayMonth(data.dueDate) : null,
              )}
            </p>
            <ul className="mt-3">
              {data.categories.map((c) => (
                <li key={c.category} className="type-body flex justify-between py-1.5 text-text">
                  <span>{t.finance.categories[c.category]}</span>
                  <span>
                    {euroShort(c.collectedCents).replace(' €', '')} / {euroShort(c.chargedCents)}
                  </span>
                </li>
              ))}
            </ul>
          </section>
        )}

        <div className="flex flex-col gap-3.5">
          <CashCard
            to={`${base}/cash?${condo}`}
            balance={data.cashBalanceCents}
            awaiting={data.awaitingController}
          />

          <h2 className="type-title-3 mt-1 text-text">{t.finance.notPaid}</h2>
          <section className="rounded-xl bg-surface px-4 py-2">
            {data.unpaid.length === 0 ? (
              <p className="type-body py-2 text-text-muted">{t.finance.noneLate}</p>
            ) : (
              <>
                <ul>
                  {data.unpaid.slice(0, 2).map((unit) => (
                    <UnpaidRow key={unit.unitId} unit={unit} />
                  ))}
                </ul>
                <Link
                  to={`${base}/unpaid?${condo}`}
                  className="type-link flex items-center justify-between py-3 text-action"
                >
                  {t.finance.seeAll(data.unpaid.length, euroShort(unpaidTotal))}
                  <ChevronRight size={18} strokeWidth={2} aria-hidden="true" />
                </Link>
              </>
            )}
          </section>

          {generate.isSuccess && (
            <FormMessage kind="success">{t.finance.charged(generate.data.created)}</FormMessage>
          )}
          {generate.isError && (
            <FormMessage kind="error">{errorMessage(generate.error)}</FormMessage>
          )}
          <div className="grid grid-cols-2 gap-2.5">
            <PillButton
              disabled={!data.hasRules || data.nextMonthCharged || generate.isPending}
              onClick={() => generate.mutate(data)}
            >
              {data.nextMonthCharged
                ? t.finance.monthCharged(monthName(data.nextMonth, true))
                : t.finance.chargeMonth(monthName(data.nextMonth))}
            </PillButton>
            <Link
              to={`${base}/rules?${condo}`}
              className="type-caption-strong flex min-h-10 items-center justify-center rounded-pill bg-surface px-3 text-center text-action"
            >
              {t.finance.rules}
            </Link>
          </div>
        </div>
      </div>
    </>
  );
}

/** "Каса · в брой" with the two quick actions (Figma 740:1204). */
function CashCard({ to, balance, awaiting }: { to: string; balance: number; awaiting: number }) {
  const [path, query] = to.split('?');
  return (
    <section className="rounded-xl bg-surface p-3.5">
      <div className="flex items-center gap-3">
        <Link to={to} className="flex min-w-0 flex-1 items-center gap-3">
          <span
            className="flex size-11 shrink-0 items-center justify-center rounded-md bg-action-soft text-action"
            aria-hidden="true"
          >
            <Banknote size={22} strokeWidth={1.7} />
          </span>
          <span className="min-w-0">
            <span className="type-caption block text-text-muted">{t.cash.card}</span>
            <span className="type-body-strong block text-text">{euro(balance)}</span>
          </span>
        </Link>
        <Link
          to={`${path}/income?${query}`}
          className="type-caption-strong flex h-9 items-center gap-1 rounded-pill bg-action-soft px-3 text-action"
        >
          <Plus size={15} strokeWidth={2.4} aria-hidden="true" />
          {t.cash.income}
        </Link>
        <Link
          to={`${path}/expense?${query}`}
          className="type-caption-strong flex h-9 items-center gap-1 rounded-pill bg-action-soft px-3 text-action"
        >
          <Minus size={15} strokeWidth={2.4} aria-hidden="true" />
          {t.cash.expense}
        </Link>
      </div>
      {awaiting > 0 && (
        <p className="type-caption mt-2 text-warning">{t.cash.awaitingCount(awaiting)}</p>
      )}
    </section>
  );
}

export function UnpaidRow({ unit }: { unit: ManagementFinance['unpaid'][number] }) {
  const late = unit.months.length;
  const { buildingId = '' } = useParams();
  const queryClient = useQueryClient();
  const remind = useMutation({
    mutationFn: () => remindUnit(unit.unitId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: financeKey(buildingId) }),
  });
  const reminded = remind.isSuccess || remindedToday(unit.lastRemindedAt);
  return (
    <li className="flex items-center gap-3 border-b border-border py-3 last:border-b-0">
      <span className="type-body-strong flex size-10 shrink-0 items-center justify-center rounded-pill bg-action-soft text-action">
        {unit.unitNumber}
      </span>
      <span className="min-w-0 flex-1">
        <span className="type-body-strong block text-text">{unit.unitLabel}</span>
        <span className="type-caption block truncate text-text-muted">
          {unit.months.map((m) => monthName(m, true)).join(', ')}
        </span>
      </span>
      <span className="flex flex-col items-end gap-1">
        <span className="type-body-strong text-text">{euroShort(unit.dueCents)}</span>
        <span
          className={`type-micro rounded-sm px-2 py-0.5 ${late >= 3 ? 'bg-danger-bg text-danger' : 'bg-warning-bg text-warning'}`}
        >
          {t.finance.months(late)}
        </span>
        <button
          type="button"
          disabled={reminded || remind.isPending}
          onClick={() => remind.mutate()}
          className="type-caption-strong min-h-8 text-action disabled:text-text-muted"
        >
          {reminded ? t.finance.reminded : t.finance.remind}
        </button>
        {remind.isError && (
          <span className="type-micro text-danger">{errorMessage(remind.error)}</span>
        )}
      </span>
    </li>
  );
}

function PillButton({
  children,
  ...rest
}: {
  children: ReactNode;
  disabled?: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      className="type-caption-strong min-h-10 rounded-pill bg-surface px-3 text-action disabled:text-text-muted"
      {...rest}
    >
      {children}
    </button>
  );
}
