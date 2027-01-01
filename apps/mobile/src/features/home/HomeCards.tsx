import { useQuery } from '@tanstack/react-query';
import { ArrowRight, ChevronRight, Wrench } from 'lucide-react';
import { ReactNode } from 'react';
import { Link } from 'react-router';
import { SkeletonLines } from '../../components/Skeleton';
import { locale, t } from '../../strings';
import { communityKey, fetchPolls, fetchSummary, Poll } from '../community/community-api';
import { fetchMeetings, meetingsKey } from '../community/meetings-api';
import {
  CATEGORIES,
  currentMonth,
  FeeCategory,
  dayMonth,
  euro,
  euroShort,
  fetchManagement,
  fetchMyFinance,
  financeKey,
  monthName,
  percent,
} from '../finance/finance-api';

/**
 * The cards of the building's start screen (Figma 714:2995 personal, 714:3210 management).
 * Each card loads its own data with the same query keys as its section, so the numbers on
 * Home and in Finance or Community are always the same. The personal cards are always there,
 * as in the design; when there is nothing to show, the card says so instead of disappearing.
 */

const CARD = 'rounded-xl bg-surface p-4';

/** "За плащане" and the open poll, side by side as in the design. */
export function DueAndPoll({ buildingId }: { buildingId: string }) {
  return (
    <div className="grid grid-cols-2 gap-3">
      <DueCard buildingId={buildingId} />
      <PollCard buildingId={buildingId} />
    </div>
  );
}

function DueCard({ buildingId }: { buildingId: string }) {
  const finance = useQuery({
    queryKey: [...financeKey(buildingId), 'me'],
    queryFn: () => fetchMyFinance(buildingId),
  });
  const units = finance.data?.units ?? [];
  const total = units.reduce((sum, u) => sum + u.dueCents, 0);
  const overdue = units.reduce(
    (sum, u) => sum + u.months.filter((m) => m.overdue).reduce((s, m) => s + m.dueCents, 0),
    0,
  );
  const first = units.find((u) => u.dueCents > 0);
  // Months come newest first: the date to show is the oldest unpaid one (it may already be late).
  const firstMonth = first?.months.filter((m) => m.dueCents > 0).at(-1);
  // A month charged late gets 10 more days, so last month can still be unpaid without being late.
  // The sum then covers two months, and the label says so instead of naming only this one.
  const unpaid = units.flatMap((u) => u.months.filter((m) => m.dueCents > 0));
  const periods = [...new Set(unpaid.map((m) => m.period))].sort();
  const earlier = unpaid
    .filter((m) => !m.overdue && m.period < currentMonth())
    .reduce((sum, m) => sum + m.dueCents, 0);
  const label =
    periods.length > 1
      ? t.home.dueForMonths(monthName(periods[0]!, true), monthName(periods.at(-1)!))
      : t.home.dueFor(monthName(periods[0] ?? currentMonth(), true));

  return (
    <section className="flex flex-col rounded-xl bg-action-soft p-3.5" aria-label={label}>
      {/* The card is as tall as the poll beside it. Without overdue months the text would leave a
          gap above the buttons, so it is centred in the free space instead. */}
      <div className="flex flex-1 flex-col justify-center">
        <h2 className="type-caption text-text-muted">{label}</h2>
        <p className="type-title-1 mt-1 text-action">{finance.data ? euro(total) : '…'}</p>
        {finance.data && (
          <p className="type-micro mt-0.5 text-text-muted">
            {first && firstMonth
              ? t.home.dueDate(dayMonth(firstMonth.dueDate), first.unitLabel.split(' · ')[0]!)
              : t.home.nothingDueText}
          </p>
        )}
        {overdue > 0 && (
          <>
            <p className="type-caption mt-2.5 text-text-muted">{t.home.includesOverdue}</p>
            <p className="type-title-3 text-danger">{euro(overdue)}</p>
          </>
        )}
        {overdue === 0 && earlier > 0 && periods[0] && (
          <p className="type-micro mt-1 text-text-muted">
            {t.home.includesEarlier(monthName(periods[0]), euro(earlier))}
          </p>
        )}
      </div>
      <div className={`grid gap-1.5 pt-3 ${first ? 'grid-cols-2' : 'grid-cols-1'}`}>
        {first && (
          <Link
            to={`/buildings/${buildingId}/finance/pay?unit=${first.unitId}`}
            className="type-caption-strong flex h-9 items-center justify-center rounded-pill bg-action px-2 text-action-text"
          >
            {t.home.pay}
          </Link>
        )}
        <Link
          to={`/buildings/${buildingId}/finance`}
          className="type-caption-strong flex h-9 items-center justify-center rounded-pill bg-surface px-2 text-action"
        >
          {t.home.details}
        </Link>
      </div>
    </section>
  );
}

/** The open poll I can still vote in; otherwise the newest open one. */
function PollCard({ buildingId }: { buildingId: string }) {
  const polls = useQuery({
    queryKey: [...communityKey(buildingId), 'polls'],
    queryFn: () => fetchPolls(buildingId),
  });
  const open = (polls.data ?? []).filter((p) => !p.closed);
  const poll: Poll | undefined = open.find((p) => p.canVote && p.myOptionId === null) ?? open[0];

  if (polls.isPending) {
    // Not "Няма активна анкета" before the answer arrives: that would be a false statement.
    return (
      <section className={`${CARD} flex flex-col`}>
        <SkeletonLines />
      </section>
    );
  }
  if (!poll) {
    return (
      <section className={`${CARD} flex flex-col`}>
        <h2 className="type-body-strong text-text">{t.home.noPoll}</h2>
        <p className="type-micro mt-1 text-text-muted">{t.home.noPollText}</p>
        <div className="mt-auto pt-3">
          <PillLink to={`/buildings/${buildingId}/community?tab=polls`}>{t.home.polls}</PillLink>
        </div>
      </section>
    );
  }
  const share = percent(poll.votedUnits, poll.totalUnits);
  const canVote = poll.canVote && poll.myOptionId === null;
  return (
    <section className={`${CARD} flex flex-col`}>
      {/* Two lines at most, so the poll never makes the row (and the fee card beside it) tall. */}
      <h2 className="type-body-strong line-clamp-2 text-text" title={poll.question}>
        {poll.question}
      </h2>
      <p className="type-micro mt-1 text-text-muted">
        {t.home.pollDeadline(dayMonth(poll.closesAt.slice(0, 10)))}
      </p>
      <div className="mt-3 flex items-center gap-2">
        <div className="h-1.5 flex-1 overflow-hidden rounded-pill bg-action-soft">
          <div className="h-full rounded-pill bg-action" style={{ width: `${share}%` }} />
        </div>
        <span className="type-micro text-text">{share}%</span>
      </div>
      <p className="type-micro mt-1 text-text-muted">
        {t.home.pollVoted(poll.votedUnits, poll.totalUnits)}
      </p>
      <div className="mt-auto pt-3">
        <PillLink to={`/buildings/${buildingId}/community?tab=polls`}>
          {canVote ? t.home.vote : t.home.pollResults}
        </PillLink>
      </div>
    </section>
  );
}

function PillLink({ to, children }: { to: string; children: ReactNode }) {
  return (
    <Link
      to={to}
      className="type-caption-strong flex h-9 w-fit items-center gap-1.5 rounded-pill bg-action-soft px-4 text-action"
    >
      {children}
      <ArrowRight size={16} strokeWidth={2} aria-hidden="true" />
    </Link>
  );
}

/** The same server-classified upcoming meetings as the Community tab. */
export function UpcomingCard({
  buildingId,
  always = false,
}: {
  buildingId: string;
  always?: boolean;
}) {
  const meetings = useQuery({
    queryKey: meetingsKey(buildingId),
    queryFn: () => fetchMeetings(buildingId),
    refetchInterval: 15_000,
  });
  const next = (meetings.data ?? [])
    .filter((m) => m.upcoming)
    .sort((a, b) => a.startsAt.localeCompare(b.startsAt))
    .slice(0, 3);
  if (next.length === 0 && !always) return null;

  return (
    <section className={CARD}>
      <div className="flex items-center justify-between">
        <h2 className="type-title-3 text-text">{t.home.upcoming}</h2>
        <Link
          to={`/buildings/${buildingId}/community?tab=meetings`}
          className="type-caption-strong flex items-center gap-1 text-action"
        >
          {t.home.allMeetings}
          <ChevronRight size={16} strokeWidth={2} aria-hidden="true" />
        </Link>
      </div>
      {meetings.isPending && (
        <div className="mt-4">
          <SkeletonLines />
        </div>
      )}
      {meetings.data && next.length === 0 && (
        <p className="type-body mt-2 text-text-muted">{t.home.noMeetings}</p>
      )}
      <ul className="mt-2 divide-y divide-border">
        {next.map((meeting) => {
          const when = new Date(meeting.startsAt);
          const weekday = when.toLocaleDateString(locale, { weekday: 'long' });
          return (
            <li key={meeting.id} className="flex items-center gap-3.5 py-2.5">
              <span className="flex w-11 shrink-0 flex-col items-center rounded-lg bg-action-soft py-1 text-action">
                <span className="type-title-3 leading-none">{when.getDate()}</span>
                <span className="type-micro">{t.home.months[when.getMonth()]!.slice(0, 3)}</span>
              </span>
              <div className="min-w-0">
                <p className="type-body-strong truncate text-text">
                  {t.meetings.kinds[meeting.kind]}
                </p>
                <p className="type-caption truncate text-text-muted">
                  {weekday[0]!.toUpperCase() + weekday.slice(1)} ·{' '}
                  {when.toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' })} ·{' '}
                  {meeting.place}
                </p>
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

const FEE_COLOURS: Record<FeeCategory, string> = {
  CLEANING: 'bg-fee-cleaning',
  ELECTRICITY: 'bg-fee-electricity',
  ELEVATOR: 'bg-fee-elevator',
  MANAGEMENT: 'bg-fee-management',
  MAINTENANCE: 'bg-fee-maintenance',
  REPAIR_FUND: 'bg-fee-repair',
  EXTRA: 'bg-fee-extra',
};

/**
 * "Таксата ти · Ноември" (Figma 751:2844): this month's fee of my apartments, split by item,
 * as a bar and a legend. With no fee this month the card is not shown.
 */
export function MonthlyFeeCard({ buildingId }: { buildingId: string }) {
  const finance = useQuery({
    queryKey: [...financeKey(buildingId), 'me'],
    queryFn: () => fetchMyFinance(buildingId),
  });
  const month = currentMonth();
  const totals = new Map<FeeCategory, number>();
  for (const unit of finance.data?.units ?? []) {
    for (const item of unit.months.find((m) => m.period === month)?.items ?? []) {
      totals.set(item.category, (totals.get(item.category) ?? 0) + item.amountCents);
    }
  }
  const parts = CATEGORIES.filter((c) => (totals.get(c) ?? 0) > 0).map((category) => ({
    category,
    cents: totals.get(category)!,
  }));
  const total = parts.reduce((sum, p) => sum + p.cents, 0);
  if (total === 0) return null;

  return (
    <section className={CARD} aria-label={t.home.monthlyFee(monthName(month, true))}>
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="type-title-3 text-action">{t.home.monthlyFee(monthName(month, true))}</h2>
        <p className="type-title-3 text-action">{euro(total)}</p>
      </div>
      <div className="mt-3 flex h-3 overflow-hidden rounded-pill" aria-hidden="true">
        {parts.map((p) => (
          <span
            key={p.category}
            className={FEE_COLOURS[p.category]}
            style={{ width: `${(p.cents / total) * 100}%` }}
          />
        ))}
      </div>
      <ul className="mt-3 grid grid-cols-2 gap-x-3 gap-y-1">
        {parts.map((p) => (
          <li
            key={p.category}
            className={`type-caption flex items-center gap-2 text-text-muted ${
              p.category === 'REPAIR_FUND' ? 'col-span-2' : ''
            }`}
          >
            <span
              className={`size-2.5 shrink-0 rounded-pill ${FEE_COLOURS[p.category]}`}
              aria-hidden="true"
            />
            {t.home.feePart(t.finance.categories[p.category], euro(p.cents))}
          </li>
        ))}
      </ul>
    </section>
  );
}

/** "Събрано за ноември" for the manager (Figma 714:3210). */
export function CollectedCard({ buildingId }: { buildingId: string }) {
  const finance = useQuery({
    queryKey: [...financeKey(buildingId), 'manage', undefined],
    queryFn: () => fetchManagement(buildingId),
  });
  const data = finance.data;
  if (!data || data.chargedCents === 0) return null;
  const share = percent(data.collectedCents, data.chargedCents);
  return (
    <Link
      to={`/buildings/${buildingId}/finance?view=management`}
      className="block rounded-xl bg-action-soft p-4"
    >
      <p className="type-caption text-text-muted">{t.home.collectedFor(monthName(data.period))}</p>
      <div className="mt-1 flex items-baseline justify-between gap-3">
        <p className="type-body-strong text-action">
          {t.home.collectedLine(
            euroShort(data.collectedCents),
            euroShort(data.chargedCents),
            data.totalUnits - data.paidUnits,
          )}
        </p>
        <span className="type-caption-strong text-action">{share}%</span>
      </div>
      <div className="mt-2 h-1.5 overflow-hidden rounded-pill bg-surface">
        <div className="h-full rounded-pill bg-action" style={{ width: `${share}%` }} />
      </div>
    </Link>
  );
}

/** "Сигнали за обработка" for the manager. */
export function SignalsToProcessCard({ buildingId }: { buildingId: string }) {
  const summary = useQuery({
    queryKey: [...communityKey(buildingId), 'summary'],
    queryFn: () => fetchSummary(buildingId),
  });
  const data = summary.data;
  if (!data || data.newIssues + data.issuesInProgress === 0) return null;
  return (
    <Link
      to={`/buildings/${buildingId}/community?tab=signals&view=management`}
      className={`${CARD} flex items-center gap-3.5`}
    >
      <span
        className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-action-soft text-action"
        aria-hidden="true"
      >
        <Wrench size={20} strokeWidth={1.7} />
      </span>
      <div className="min-w-0 flex-1">
        <h2 className="type-title-3 text-text">{t.home.signalsToProcess}</h2>
        <p className="type-caption text-text-muted">
          {t.home.signalsCount(data.newIssues, data.issuesInProgress)}
        </p>
      </div>
      <ChevronRight size={20} strokeWidth={2} className="text-action" aria-hidden="true" />
    </Link>
  );
}
