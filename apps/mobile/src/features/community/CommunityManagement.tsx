import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  BarChart3,
  CalendarPlus,
  ChevronRight,
  FileText,
  Megaphone,
  ShieldCheck,
  Undo2,
  Wrench,
} from 'lucide-react';
import { ReactNode, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { Button } from '../../components/Button';
import { FormMessage } from '../../components/FormMessage';
import { errorMessage, fieldErrorMessage } from '../../lib/error-message';
import { locale, t } from '../../strings';
import {
  communityKey,
  decideWithdrawal,
  fetchSummary,
  fetchWithdrawals,
  postAnnouncement,
  remaining,
} from './community-api';
import { ChatSubLayout } from './ContactsScreens';
import { meetingDate } from './MeetingsTab';

/** ЗУЕС чл. 16: the protocol must be put up within 7 days of the meeting. */
function protocolDeadline(startsAt: string): string {
  const deadline = new Date(Date.parse(startsAt) + 7 * 86_400_000);
  const shown = deadline.toLocaleDateString(locale, { day: 'numeric', month: 'long' });
  return t.manageCommunity.protocolDue(shown, deadline.getTime() < Date.now());
}

/** „Управление на общността“ (Figma 685:2390): what waits for the manager, and what to create. */
export function CommunityManagement({ buildingId }: { buildingId: string }) {
  const summary = useQuery({
    queryKey: [...communityKey(buildingId), 'summary'],
    queryFn: () => fetchSummary(buildingId),
  });
  const data = summary.data;
  const base = `/buildings/${buildingId}/community`;
  const nothing =
    data &&
    !data.newIssues &&
    !data.issuesInProgress &&
    !data.withdrawals &&
    !data.polls.length &&
    !data.protocols.length;

  return (
    <section className="mt-4 flex flex-col">
      <h2 className="type-title-2 text-action">{t.manageCommunity.title}</h2>
      {summary.isError && <FormMessage kind="error">{errorMessage(summary.error)}</FormMessage>}
      {data && (
        <>
          <h3 className="type-body-strong mt-4 text-text">{t.manageCommunity.waiting}</h3>
          <ul className="mt-2 divide-y divide-border rounded-xl bg-surface px-4">
            {nothing && (
              <li className="type-body py-4 text-text-muted">{t.manageCommunity.nothing}</li>
            )}
            {(data.newIssues > 0 || data.issuesInProgress > 0) && (
              <Row
                to={`${base}?tab=signals`}
                icon={<Wrench size={20} />}
                title={t.manageCommunity.signals}
                value={t.manageCommunity.signalsValue(data.newIssues, data.issuesInProgress)}
                badge={data.newIssues + data.issuesInProgress}
              />
            )}
            {data.withdrawals > 0 && (
              <Row
                to={`${base}/withdrawals`}
                icon={<Undo2 size={20} />}
                title={t.manageCommunity.withdrawals}
                value={t.manageCommunity.withdrawalsValue(data.withdrawals)}
                badge={data.withdrawals}
              />
            )}
            {data.polls.map((poll) => (
              <Row
                key={poll.id}
                to={`${base}?tab=polls`}
                icon={<BarChart3 size={20} />}
                title={t.manageCommunity.poll(poll.question)}
                value={t.manageCommunity.pollValue(
                  poll.votedUnits,
                  poll.totalUnits,
                  remaining(poll.closesAt).toLowerCase(),
                )}
              />
            ))}
            {data.protocols.map((item) => (
              <Row
                key={item.meetingId}
                to={`${base}/meetings/${item.meetingId}/protocol`}
                icon={<FileText size={20} />}
                title={t.manageCommunity.protocol(t.meetings.kinds[item.kind])}
                value={`${t.manageCommunity.protocolValue(item.draft, meetingDate(item.startsAt).date)} · ${protocolDeadline(item.startsAt)}`}
              />
            ))}
          </ul>

          <h3 className="type-body-strong mt-5 text-text">{t.manageCommunity.create}</h3>
          <div className="mt-2 grid grid-cols-3 gap-2.5">
            <Tile
              to={`${base}/announcements/new`}
              icon={<Megaphone size={20} />}
              label={t.manageCommunity.announcement}
            />
            <Tile
              to={`${base}/polls/new`}
              icon={<BarChart3 size={20} />}
              label={t.manageCommunity.poll2}
            />
            <Tile
              to={`${base}/meetings/new`}
              icon={<CalendarPlus size={20} />}
              label={t.manageCommunity.meeting}
            />
          </div>

          <ul className="mt-3 rounded-xl bg-surface px-4">
            <Row
              to={`/buildings/${buildingId}/chat/${data.buildingChatId}`}
              icon={<ShieldCheck size={20} />}
              title={t.manageCommunity.moderation}
              value={t.manageCommunity.moderationValue(data.buildingChatMembers)}
            />
          </ul>
        </>
      )}
    </section>
  );
}

function Row({
  to,
  icon,
  title,
  value,
  badge,
}: {
  to: string;
  icon: ReactNode;
  title: string;
  value: string;
  badge?: number;
}) {
  return (
    <li>
      <Link to={to} className="flex items-center gap-3 py-3.5">
        <span
          className="flex size-10 shrink-0 items-center justify-center rounded-md bg-action-soft text-action"
          aria-hidden="true"
        >
          {icon}
        </span>
        <span className="min-w-0 flex-1">
          <span className="type-body-strong block truncate text-text">{title}</span>
          <span className="type-caption block truncate text-text-muted">{value}</span>
        </span>
        {badge ? (
          <span className="flex size-6 items-center justify-center rounded-pill bg-action text-[12px] font-semibold text-action-text">
            {badge}
          </span>
        ) : null}
        <ChevronRight size={18} className="text-action" aria-hidden="true" />
      </Link>
    </li>
  );
}

function Tile({ to, icon, label }: { to: string; icon: ReactNode; label: string }) {
  return (
    <Link to={to} className="flex flex-col gap-3 rounded-xl bg-surface p-3.5">
      <span
        className="flex size-10 items-center justify-center rounded-md bg-action-soft text-action"
        aria-hidden="true"
      >
        {icon}
      </span>
      <span className="type-body-strong text-text">{label}</span>
    </Link>
  );
}

/** ISSUE03–04: every pending withdrawal request with the full reason and the confirmations. */
export function WithdrawalsScreen() {
  const { buildingId = '' } = useParams();
  const queryClient = useQueryClient();
  const list = useQuery({
    queryKey: [...communityKey(buildingId), 'withdrawals'],
    queryFn: () => fetchWithdrawals(buildingId),
  });
  const decide = useMutation({
    mutationFn: ({ id, approve }: { id: string; approve: boolean }) =>
      decideWithdrawal(id, approve),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: communityKey(buildingId) }),
  });
  return (
    <ChatSubLayout
      title={t.signals.withdrawalsTitle}
      back={`/buildings/${buildingId}/community?view=management`}
    >
      {list.isError && <FormMessage kind="error">{errorMessage(list.error)}</FormMessage>}
      {decide.isError && <FormMessage kind="error">{fieldErrorMessage(decide.error)}</FormMessage>}
      {list.data?.length === 0 && (
        <p className="type-body py-4 text-center text-text-muted">{t.signals.noWithdrawals}</p>
      )}
      <ul className="flex flex-col gap-3">
        {list.data?.map((request) => (
          <li key={request.id} className="rounded-xl bg-surface p-4">
            <p className="type-title-3 text-text">{request.issueTitle}</p>
            <p className="type-caption mt-1 text-text-muted">
              {t.signals.requestBy(request.requesterName, request.confirmations)}
            </p>
            <p className="type-body mt-3 whitespace-pre-wrap text-text">{request.reason}</p>
            <div className="mt-4 grid grid-cols-2 gap-2.5">
              <Button
                size="regular"
                loading={decide.isPending}
                onClick={() => decide.mutate({ id: request.id, approve: true })}
              >
                {t.signals.approve}
              </Button>
              <Button
                size="regular"
                variant="secondary"
                className="bg-action-soft"
                loading={decide.isPending}
                onClick={() => decide.mutate({ id: request.id, approve: false })}
              >
                {t.signals.reject}
              </Button>
            </div>
          </li>
        ))}
      </ul>
    </ChatSubLayout>
  );
}

/** „Обявление“ (NOT02): a message from the management, highlighted in the building chat. */
export function AnnouncementScreen() {
  const { buildingId = '' } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [text, setText] = useState('');
  const send = useMutation({
    mutationFn: () => postAnnouncement(buildingId, text.trim()),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['chat', buildingId] });
      navigate(`/buildings/${buildingId}/community`, { replace: true });
    },
  });
  return (
    <ChatSubLayout
      title={t.manageCommunity.announcementTitle}
      back={`/buildings/${buildingId}/community?view=management`}
    >
      <form
        className="flex flex-1 flex-col gap-4"
        onSubmit={(event) => {
          event.preventDefault();
          if (text.trim().length >= 2) send.mutate();
        }}
      >
        <label className="flex flex-col gap-2">
          <span className="type-label text-text">{t.manageCommunity.announcementLabel}</span>
          <textarea
            value={text}
            maxLength={2000}
            placeholder={t.manageCommunity.announcementPlaceholder}
            onChange={(event) => setText(event.target.value)}
            className="type-input min-h-36 rounded-md border border-border-strong bg-surface p-3.5 text-text outline-none focus:border-action"
          />
        </label>
        <p className="type-caption text-text-muted">{t.manageCommunity.announcementNote}</p>
        {send.isError && <FormMessage kind="error">{fieldErrorMessage(send.error)}</FormMessage>}
        <Button
          type="submit"
          className="mt-auto"
          disabled={text.trim().length < 2}
          loading={send.isPending}
        >
          {t.manageCommunity.publish}
        </Button>
      </form>
    </ChatSubLayout>
  );
}
