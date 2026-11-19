import { useQuery } from '@tanstack/react-query';
import { ArrowRight, ChevronRight, Wrench } from 'lucide-react';
import { Link } from 'react-router';
import { t } from '../../strings/bg';
import {
  communityKey,
  fetchIssues,
  fetchPolls,
  fetchSummary,
  Poll,
} from '../community/community-api';
import { fetchMeetings, meetingsKey } from '../community/meetings-api';
import {
  currentMonth,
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
 * Home and in Finance or Community are always the same, and a card with nothing to say is hidden.
 */

const CARD = 'rounded-xl bg-surface p-4';

/** "За плащане" and the open poll, side by side (or the debt alone across the width). */
export function DueAndPoll({ buildingId }: { buildingId: string }) {
  const poll = useOpenPoll(buildingId);
  return (
    <div className={`grid gap-3 ${poll ? 'grid-cols-2' : 'grid-cols-1'}`}>
      <DueCard buildingId={buildingId} />
      {poll && <PollCard poll={poll} buildingId={buildingId} />}
    </div>
  );
}

function DueCard({ buildingId }: { buildingId: string }) {
  const finance = useQuery({
    queryKey: [...financeKey(buildingId), 'me'],
    queryFn: () => fetchMyFinance(buildingId),
  });
  const units = finance.data?.units ?? [];
  if (units.length === 0) return null;
  const total = units.reduce((sum, u) => sum + u.dueCents, 0);
  const overdue = units.reduce(
    (sum, u) => sum + u.months.filter((m) => m.overdue).reduce((s, m) => s + m.dueCents, 0),
    0,
  );
  const first = units.find((u) => u.dueCents > 0);
  const firstMonth = first?.months.find((m) => m.dueCents > 0);

  return (
    <section
      className={`${CARD} flex flex-col`}
      aria-label={t.home.dueFor(monthName(currentMonth(), true))}
    >
      {total === 0 ? (
        <>
          <h2 className="type-caption text-text-muted">{t.home.nothingDue}</h2>
          <p className="type-body mt-1 text-text">{t.home.nothingDueText}</p>
        </>
      ) : (
        <>
          <h2 className="type-caption text-text-muted">
            {t.home.dueFor(monthName(currentMonth(), true))}
          </h2>
          <p className="type-title-1 mt-1 text-action">{euro(total)}</p>
          {first && firstMonth && (
            <p className="type-micro mt-0.5 text-text-muted">
              {t.home.dueDate(dayMonth(firstMonth.dueDate), first.unitLabel)}
            </p>
          )}
          {overdue > 0 && (
            <>
              <p className="type-caption mt-2.5 text-text-muted">{t.home.includesOverdue}</p>
              <p className="type-title-3 text-danger">{euro(overdue)}</p>
            </>
          )}
        </>
      )}
      <div className="mt-auto flex flex-wrap gap-1.5 pt-3">
        {first && (
          <Link
            to={`/buildings/${buildingId}/finance/pay?unit=${first.unitId}`}
            className="type-caption-strong flex h-9 items-center rounded-pill bg-action px-3 text-action-text"
          >
            {t.home.pay}
          </Link>
        )}
        <Link
          to={`/buildings/${buildingId}/finance`}
          className="type-caption-strong flex h-9 items-center rounded-pill bg-action-soft px-3 text-action"
        >
          {t.home.details}
        </Link>
      </div>
    </section>
  );
}

/** The open poll I can still vote in; otherwise the newest open one. */
function useOpenPoll(buildingId: string): Poll | undefined {
  const polls = useQuery({
    queryKey: [...communityKey(buildingId), 'polls'],
    queryFn: () => fetchPolls(buildingId),
  });
  const open = (polls.data ?? []).filter((p) => !p.closed);
  return open.find((p) => p.canVote && p.myOptionId === null) ?? open[0];
}

function PollCard({ poll, buildingId }: { poll: Poll; buildingId: string }) {
  const share = percent(poll.votedUnits, poll.totalUnits);
  const canVote = poll.canVote && poll.myOptionId === null;
  return (
    <section className={`${CARD} flex flex-col`}>
      <h2 className="type-body-strong line-clamp-4 text-text">{poll.question}</h2>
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
        <Link
          to={`/buildings/${buildingId}/community?tab=polls`}
          className="type-caption-strong flex h-9 w-fit items-center gap-1.5 rounded-pill bg-action-soft px-4 text-action"
        >
          {canVote ? t.home.vote : t.home.pollResults}
          <ArrowRight size={16} strokeWidth={2} aria-hidden="true" />
        </Link>
      </div>
    </section>
  );
}

/** The next three meetings that are not cancelled. */
export function UpcomingCard({ buildingId }: { buildingId: string }) {
  const meetings = useQuery({
    queryKey: meetingsKey(buildingId),
    queryFn: () => fetchMeetings(buildingId),
  });
  const next = (meetings.data ?? [])
    .filter((m) => !m.past && !m.cancelled)
    .sort((a, b) => a.startsAt.localeCompare(b.startsAt))
    .slice(0, 3);
  if (next.length === 0) return null;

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
      <ul className="mt-2 divide-y divide-border">
        {next.map((meeting) => {
          const when = new Date(meeting.startsAt);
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
                  {when.toLocaleDateString('bg-BG', { weekday: 'long' })} ·{' '}
                  {when.toLocaleTimeString('bg-BG', { hour: '2-digit', minute: '2-digit' })} ·{' '}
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

/** My signals that are still open; the first one opens the Signals tab. */
export function MySignalsCard({ buildingId }: { buildingId: string }) {
  const issues = useQuery({
    queryKey: [...communityKey(buildingId), 'issues', false],
    queryFn: () => fetchIssues(buildingId, false),
  });
  const mine = (issues.data ?? []).filter((issue) => issue.mine);
  if (mine.length === 0) return null;
  return (
    <section className="rounded-xl bg-action-soft p-4">
      <div className="flex items-center gap-3">
        <Wrench size={22} strokeWidth={1.7} className="text-action" aria-hidden="true" />
        <div>
          <h2 className="type-title-3 text-action">{t.home.mySignals}</h2>
          <p className="type-caption text-text-muted">{t.home.activeSignals(mine.length)}</p>
        </div>
      </div>
      <Link
        to={`/buildings/${buildingId}/community?tab=signals`}
        className="type-body mt-3 flex items-center justify-between gap-3 rounded-lg bg-surface px-4 py-3 text-text"
      >
        <span className="truncate">{mine[0]!.title}</span>
        <ChevronRight
          size={18}
          strokeWidth={2}
          className="shrink-0 text-text-muted"
          aria-hidden="true"
        />
      </Link>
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
