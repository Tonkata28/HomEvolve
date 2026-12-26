import { useQuery } from '@tanstack/react-query';
import { CashChecksSection } from './CashChecks';
import { ChevronRight, Download, FileText, ReceiptText } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router';
import { AppLayout } from '../../components/AppLayout';
import { FormMessage } from '../../components/FormMessage';
import { Skeleton } from '../../components/Skeleton';
import { openPdf } from '../community/meetings-api';
import { apiFile } from '../../lib/api-client';
import { errorMessage } from '../../lib/error-message';
import { t } from '../../strings';
import { BackButton, Group } from '../home/HelpScreen';
import {
  currentMonth,
  euro,
  euroShort,
  fetchHistory,
  fetchManagement,
  fetchReport,
  financeKey,
  monthName,
} from './finance-api';
import { fetchExpenses } from './cash-api';
import { ExpenseLink } from './ExpenseScreens';
import { UnpaidRow } from './FinanceScreen';

/** The month's expenses, open to every owner (FIN10). Each opens its document and can be disputed. */
function MonthExpenses({
  buildingId,
  condominiumId,
  month,
}: {
  buildingId: string;
  condominiumId: string;
  month: string;
}) {
  const query = useQuery({
    queryKey: [...financeKey(buildingId), 'expenses', condominiumId, month],
    queryFn: () => fetchExpenses(buildingId, condominiumId, month),
  });
  if (!query.data?.length) return null;
  return (
    <section className="rounded-xl bg-surface px-4 py-2">
      <h2 className="type-body-strong py-2 text-text">{t.cash.monthExpenses}</h2>
      <ul>
        {query.data.map((row) => (
          <ExpenseLink key={row.id} row={row} buildingId={buildingId} />
        ))}
      </ul>
    </section>
  );
}

function useIds() {
  const { buildingId = '' } = useParams();
  const [params] = useSearchParams();
  return { buildingId, condominiumId: params.get('condominium') ?? '' };
}

function Back({ to }: { to: string }) {
  const navigate = useNavigate();
  return <BackButton onClick={() => navigate(to)} />;
}

/** "Не са платили" in full (Figma 722:7004). Only for the manager. */
export function UnpaidScreen() {
  const { buildingId, condominiumId } = useIds();
  const query = useQuery({
    queryKey: [...financeKey(buildingId), 'manage', condominiumId],
    queryFn: () => fetchManagement(buildingId, condominiumId),
  });
  return (
    <AppLayout
      leading={<Back to={`/buildings/${buildingId}/finance?view=management`} />}
      title={t.finance.unpaidTitle}
    >
      {query.isError && <FormMessage kind="error">{errorMessage(query.error)}</FormMessage>}
      {query.data && (
        <section className="rounded-xl bg-surface px-4 py-1">
          {query.data.unpaid.length === 0 ? (
            <p className="type-body py-3 text-text-muted">{t.finance.noneLate}</p>
          ) : (
            <ul>
              {query.data.unpaid.map((unit) => (
                <UnpaidRow key={unit.unitId} unit={unit} />
              ))}
            </ul>
          )}
        </section>
      )}
    </AppLayout>
  );
}

/** "История и фондове" (Figma 706:2286). */
export function HistoryScreen() {
  const { buildingId, condominiumId } = useIds();
  const query = useQuery({
    queryKey: [...financeKey(buildingId), 'history', condominiumId],
    queryFn: () => fetchHistory(buildingId, condominiumId),
  });
  const thisMonth = currentMonth();
  return (
    <AppLayout
      leading={<Back to={`/buildings/${buildingId}/finance?view=management`} />}
      title={t.finance.historyTitle}
    >
      {query.isError && <FormMessage kind="error">{errorMessage(query.error)}</FormMessage>}
      {query.data && (
        <>
          <Group title={t.finance.fundsTitle}>
            {query.data.funds.map((fund) => (
              <li key={fund.fund} className="type-body flex justify-between py-3.5 text-text">
                <span>{t.finance.funds[fund.fund]}</span>
                <span>{euro(fund.balanceCents)}</span>
              </li>
            ))}
          </Group>
          <p className="type-caption -mt-3 mb-5 px-1 text-text-muted">{t.finance.fundsNote}</p>
          <Group title={t.finance.whereTitle}>
            <li className="type-body flex justify-between py-3.5 text-text">
              <span>{t.finance.inCash}</span>
              <span>{euro(query.data.cashCents)}</span>
            </li>
            <li className="type-body flex justify-between py-3.5 text-text">
              <span>{t.finance.onAccount}</span>
              <span>{euro(query.data.accountCents)}</span>
            </li>
          </Group>
          <p className="type-caption -mt-3 mb-5 px-1 text-text-muted">{t.finance.whereNote}</p>
          <Group title={t.finance.byMonth}>
            {query.data.months.map((month) => (
              <li key={month.period} className="type-body flex justify-between py-3.5 text-text">
                <span>
                  {monthName(month.period, true)}
                  {month.period === thisMonth ? ` · ${t.finance.current}` : ''}
                </span>
                <span>
                  {euroShort(month.collectedCents).replace(' €', '')} /{' '}
                  {euroShort(month.chargedCents)}
                </span>
              </li>
            ))}
          </Group>
          <Link
            to={`/buildings/${buildingId}/finance/reports?condominium=${condominiumId}&manage=1`}
            className="flex items-center gap-3.5 rounded-xl bg-surface p-4"
          >
            <span
              className="flex size-11 items-center justify-center rounded-md bg-action-soft text-action"
              aria-hidden="true"
            >
              <ReceiptText size={22} strokeWidth={1.7} />
            </span>
            <span className="min-w-0 flex-1">
              <span className="type-body-strong block text-text">{t.finance.reportsAndCsv}</span>
              <span className="type-caption block text-text-muted">{t.finance.reportsHint}</span>
            </span>
            <ChevronRight size={20} className="text-action" aria-hidden="true" />
          </Link>
        </>
      )}
    </AppLayout>
  );
}

/**
 * "Отчети" (Figma 708:2704): totals of a month, open to every member of the building (FIN07).
 * Expenses come with the cash book; until then the card shows what was collected per item.
 */
export function ReportsScreen() {
  const { buildingId, condominiumId } = useIds();
  const [params] = useSearchParams();
  const asManager = params.get('manage') === '1';
  const [month, setMonth] = useState<string | undefined>();
  const [downloadError, setDownloadError] = useState<unknown>(null);
  const query = useQuery({
    queryKey: [...financeKey(buildingId), 'report', condominiumId, month],
    queryFn: () => fetchReport(buildingId, condominiumId, month),
  });
  const report = query.data;
  // Collected and paid out side by side, per item: a category with expenses but no charges still shows.
  const rows = report
    ? [
        ...report.categories.map((c) => ({
          category: c.category,
          collectedCents: c.collectedCents,
          paidCents: report.expenses.find((e) => e.category === c.category)?.amountCents ?? 0,
        })),
        ...report.expenses
          .filter((e) => !report.categories.some((c) => c.category === e.category))
          .map((e) => ({ category: e.category, collectedCents: 0, paidCents: e.amountCents })),
      ]
    : [];

  async function downloadCsv() {
    if (!report) return;
    setDownloadError(null);
    try {
      const file = await apiFile(
        `/buildings/${buildingId}/finance/report.csv?condominiumId=${condominiumId}&month=${report.period}`,
      );
      const link = document.createElement('a');
      link.href = URL.createObjectURL(file);
      link.download = `homevolve-${report.period.slice(0, 7)}.csv`;
      link.click();
      URL.revokeObjectURL(link.href);
    } catch (error) {
      setDownloadError(error);
    }
  }

  return (
    <AppLayout
      leading={
        <Back to={`/buildings/${buildingId}/finance${asManager ? '?view=management' : ''}`} />
      }
      title={t.finance.reports}
      trailing={
        report && report.periods.length > 0 ? (
          <select
            aria-label={t.finance.month}
            value={report.period}
            onChange={(event) => setMonth(event.target.value)}
            className="type-caption-strong h-9 rounded-pill bg-surface px-3 text-action"
          >
            {report.periods.map((period) => (
              <option key={period} value={period}>
                {monthName(period, true)} {period.slice(0, 4)}
              </option>
            ))}
          </select>
        ) : undefined
      }
    >
      {query.isError && <FormMessage kind="error">{errorMessage(query.error)}</FormMessage>}
      {query.isPending && <Skeleton shape="card" />}
      {report && (
        <div className="flex flex-col gap-3.5">
          <section className="rounded-xl bg-surface p-4">
            <p className="type-caption text-text-muted">
              {t.finance.collectedInBuilding(monthName(report.period))}
            </p>
            <p className="type-display mt-1 text-action">
              {euroShort(report.collectedCents).replace(' €', '')} /{' '}
              {euroShort(report.chargedCents)}
            </p>
            <p className="type-caption-strong mt-4 text-action">
              {report.expenses.length > 0 ? t.cash.byCategoryWithPaid : t.finance.byCategory}
            </p>
            {rows.length === 0 && (
              <p className="type-body py-1.5 text-text-muted">{t.finance.noChargesMonth}</p>
            )}
            <ul className="mt-1">
              {rows.map((row) => (
                <li
                  key={row.category}
                  className="type-body flex justify-between gap-3 py-1.5 text-text"
                >
                  <span>{t.finance.categories[row.category]}</span>
                  <span className="text-right">
                    {euro(row.collectedCents)}
                    {row.paidCents > 0 && (
                      <span className="type-caption block text-text-muted">
                        {t.cash.paidOut(euro(row.paidCents))}
                      </span>
                    )}
                  </span>
                </li>
              ))}
              {report.expensesCents > 0 && (
                <li className="type-body-strong flex justify-between pt-2 text-text">
                  <span>{t.cash.expensesTotal}</span>
                  <span>{euro(report.expensesCents)}</span>
                </li>
              )}
            </ul>
          </section>
          <MonthExpenses
            buildingId={buildingId}
            condominiumId={condominiumId}
            month={report.period}
          />
          {asManager && (
            <button
              type="button"
              onClick={downloadCsv}
              className="flex items-center gap-3.5 rounded-xl bg-surface p-4 text-left"
            >
              <span
                className="flex size-11 items-center justify-center rounded-md bg-action-soft text-action"
                aria-hidden="true"
              >
                <Download size={22} strokeWidth={1.7} />
              </span>
              <span className="type-body-strong flex-1 text-text">{t.finance.downloadCsv}</span>
            </button>
          )}
          <button
            type="button"
            onClick={() => {
              setDownloadError(null);
              const place = condominiumId ? `condominiumId=${condominiumId}&` : '';
              openPdf(
                `/buildings/${buildingId}/finance/annual.pdf?${place}year=${report.period.slice(0, 4)}`,
              ).catch(setDownloadError);
            }}
            className="flex items-center gap-3.5 rounded-xl bg-surface p-4 text-left"
          >
            <span
              className="flex size-11 shrink-0 items-center justify-center rounded-md bg-action-soft text-action"
              aria-hidden="true"
            >
              <FileText size={22} strokeWidth={1.7} />
            </span>
            <span className="min-w-0 flex-1">
              <span className="type-body-strong block text-text">
                {t.finance.annualReport(report.period.slice(0, 4))}
              </span>
              <span className="type-caption block text-text-muted">{t.finance.annualHint}</span>
            </span>
          </button>
          {downloadError ? (
            <FormMessage kind="error">{errorMessage(downloadError)}</FormMessage>
          ) : null}
          {condominiumId && <CashChecksSection condominiumId={condominiumId} />}
        </div>
      )}
    </AppLayout>
  );
}
