import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CalendarDays, Check, ChevronRight, ClipboardList, FileText, Plus, X } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router';
import { Button } from '../../components/Button';
import { FormMessage } from '../../components/FormMessage';
import { Skeleton } from '../../components/Skeleton';
import { errorMessage, fieldErrorMessage } from '../../lib/error-message';
import { locale, t } from '../../strings';
import { fetchHome, homeKey } from '../home/home-api';
import { fetchMeetings, Meeting, meetingsKey, openPdf, Result, setIntention } from './meetings-api';
import { BottomSheet } from './ui';
import { MeetingRoomLink } from './MeetingRoomLink';

export function meetingDate(iso: string): { date: string; time: string } {
  const when = new Date(iso);
  return {
    date: when.toLocaleDateString(locale, {
      day: 'numeric',
      month: 'long',
      year: 'numeric',
      timeZone: 'Europe/Sofia',
    }),
    time: when.toLocaleTimeString(locale, {
      hour: '2-digit',
      minute: '2-digit',
      timeZone: 'Europe/Sofia',
    }),
  };
}

const RESULT_TONE: Record<Result, string> = {
  ACCEPTED: 'text-success',
  REJECTED: 'text-danger',
  POSTPONED: 'text-text-muted',
  NO_DECISION: 'text-text-muted',
};

/** „Събрания“ for residents (Figma 684:1473, resident_meetings.md). */
export function MeetingsTab({ buildingId }: { buildingId: string }) {
  const meetings = useQuery({
    queryKey: meetingsKey(buildingId),
    queryFn: () => fetchMeetings(buildingId),
    refetchInterval: 15_000,
  });
  const home = useQuery({ queryKey: homeKey(buildingId), queryFn: () => fetchHome(buildingId) });
  const [openId, setOpenId] = useState<string | null>(null);
  const list = meetings.data ?? [];
  const upcoming = list.filter((m) => m.upcoming);
  const history = list.filter((m) => !m.upcoming);
  const open = list.find((m) => m.id === openId);

  return (
    <section className="mt-5 flex flex-col">
      {meetings.isError && <FormMessage kind="error">{errorMessage(meetings.error)}</FormMessage>}
      <h2 className="type-title-3 text-text">
        {upcoming.length > 1 ? t.meetings.upcomingMany : t.meetings.upcoming}
      </h2>
      {meetings.isPending && <Skeleton className="mt-3" />}
      {upcoming.length > 0
        ? upcoming.map((meeting) => (
            <UpcomingCard key={meeting.id} meeting={meeting} buildingId={buildingId} />
          ))
        : meetings.isSuccess && (
            <div className="mt-3 flex gap-3">
              <CalendarDays
                size={22}
                className="mt-0.5 shrink-0 text-text-muted"
                aria-hidden="true"
              />
              <div>
                <p className="type-body-strong text-text">{t.meetings.noneTitle}</p>
                <p className="type-caption mt-1 text-text-muted">{t.meetings.noneText}</p>
              </div>
            </div>
          )}
      {home.data?.management && (
        <Link
          to={`/buildings/${buildingId}/community/meetings/new`}
          className="type-body-strong mt-3 flex h-11 items-center justify-center gap-1.5 rounded-pill bg-surface text-action"
        >
          <Plus size={18} aria-hidden="true" />
          {t.meetings.plan}
        </Link>
      )}

      <h2 className="type-title-3 mt-6 text-text">{t.meetings.history}</h2>
      {history.length === 0 && meetings.isSuccess && (
        <div className="mt-3">
          <p className="type-body-strong text-text">{t.meetings.noHistoryTitle}</p>
          <p className="type-caption mt-1 text-text-muted">{t.meetings.noHistoryText}</p>
        </div>
      )}
      <ul className="cards mt-3 flex flex-col gap-3">
        {history.map((meeting) => {
          const { date } = meetingDate(meeting.startsAt);
          const status = meeting.cancelled
            ? t.meetings.cancelled
            : meeting.protocol?.status === 'PUBLISHED'
              ? `${t.meetings.decisions(meeting.decisions.filter((d) => d.result === 'ACCEPTED' || d.result === 'REJECTED').length, meeting.kind)} · ${t.meetings.protocolReady}`
              : t.meetings.protocolDraft;
          return (
            <li key={meeting.id}>
              <button
                type="button"
                aria-label={t.meetings.open(t.meetings.kinds[meeting.kind])}
                onClick={() => setOpenId(meeting.id)}
                className="flex w-full items-center gap-3 rounded-xl bg-surface p-4 text-left"
              >
                <span className="min-w-0 flex-1">
                  <span className="type-title-3 block text-text">
                    {t.meetings.kinds[meeting.kind]}
                  </span>
                  <span className="type-caption mt-1 block text-text-muted">{date}</span>
                  <span className="type-caption mt-1 block text-text-muted">{status}</span>
                </span>
                <ChevronRight size={20} className="text-action" aria-hidden="true" />
              </button>
            </li>
          );
        })}
      </ul>
      {open && (
        <MeetingSheet meeting={open} buildingId={buildingId} onClose={() => setOpenId(null)} />
      )}
    </section>
  );
}

function UpcomingCard({ meeting, buildingId }: { meeting: Meeting; buildingId: string }) {
  const queryClient = useQueryClient();
  const [fileError, setFileError] = useState<unknown>(null);
  const intention = useMutation({
    mutationFn: (going: boolean) => setIntention(meeting.id, going),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: meetingsKey(buildingId) }),
  });
  const { date, time } = meetingDate(meeting.startsAt);

  return (
    <article className="mt-3 rounded-xl bg-surface p-4">
      <h3 className="type-title-3 text-text">{t.meetings.kinds[meeting.kind]}</h3>
      <p className="type-title-3 mt-2 text-action">{t.meetings.when(date, time)}</p>
      <p className="type-body mt-2 text-text">{t.meetings.place(meeting.place)}</p>
      <p className="type-caption text-text-muted">{t.meetings.formats[meeting.format]}</p>
      <h4 className="type-body-strong mt-4 text-text">{t.meetings.agenda}</h4>
      <ol className="mt-1">
        {meeting.agenda.map((item, i) => (
          <li key={item.id} className="type-body text-text">
            {i + 1}. {item.title}
          </li>
        ))}
      </ol>
      {meeting.kind === 'DISCUSSION' && (
        <p className="type-caption mt-2 text-text-muted">{t.meetings.discussionNote}</p>
      )}
      {meeting.canIntend && (
        <>
          <div className="mt-4 grid grid-cols-2 gap-2.5">
            <button
              type="button"
              aria-pressed={meeting.myIntention === true}
              onClick={() => intention.mutate(true)}
              className={`type-caption-strong flex h-11 items-center justify-center gap-1.5 rounded-pill ${
                meeting.myIntention === true
                  ? 'bg-action text-action-text'
                  : 'bg-action-soft text-action'
              }`}
            >
              <Check size={16} aria-hidden="true" />
              {t.meetings.going}
            </button>
            <button
              type="button"
              aria-pressed={meeting.myIntention === false}
              onClick={() => intention.mutate(false)}
              className={`type-caption-strong flex h-11 items-center justify-center gap-1.5 rounded-pill ${
                meeting.myIntention === false
                  ? 'bg-danger text-action-text'
                  : 'bg-danger-bg text-danger'
              }`}
            >
              <X size={16} aria-hidden="true" />
              {t.meetings.notGoing}
            </button>
          </div>
          <p className="type-micro mt-2 text-text-muted">{t.meetings.intentionNote}</p>
        </>
      )}
      {meeting.internalVideo && <MeetingRoomLink meetingId={meeting.id} buildingId={buildingId} />}
      {meeting.onlineUrl && (
        <div className="mt-3 flex flex-wrap gap-2">
          <a
            href={meeting.onlineUrl}
            target="_blank"
            rel="noreferrer"
            className="type-caption-strong flex h-10 items-center rounded-pill bg-action px-4 text-action-text"
          >
            {t.meetings.join}
          </a>
        </div>
      )}
      {meeting.canManage && (
        <div className="mt-3 border-t border-border pt-3">
          <p className="type-caption text-text-muted">
            {t.meetings.goingCount(meeting.going, meeting.notGoing)}
          </p>
          <div className="mt-2 flex flex-wrap gap-x-5">
            <Link
              to={`/buildings/${buildingId}/community/meetings/${meeting.id}/protocol`}
              className="type-caption-strong flex h-10 items-center gap-1.5 text-action"
            >
              <ClipboardList size={16} aria-hidden="true" />
              {t.meetings.assistant}
            </Link>
            {/* The formal invitation (PDF) is the manager's document to print or send. */}
            <button
              type="button"
              onClick={() => openPdf(`/meetings/${meeting.id}/invitation.pdf`).catch(setFileError)}
              className="type-caption-strong flex h-10 items-center gap-1.5 text-action"
            >
              <FileText size={16} aria-hidden="true" />
              {t.meetings.invitation}
            </button>
          </div>
        </div>
      )}
      {intention.isError || fileError ? (
        <div className="mt-2">
          <FormMessage kind="error">{fieldErrorMessage(intention.error ?? fileError)}</FormMessage>
        </div>
      ) : null}
    </article>
  );
}

/** A past meeting in a bottom sheet: topics, decisions only from a published protocol, the protocol. */
function MeetingSheet({
  meeting,
  buildingId,
  onClose,
}: {
  meeting: Meeting;
  buildingId: string;
  onClose: () => void;
}) {
  const [fileError, setFileError] = useState<unknown>(null);
  const { date, time } = meetingDate(meeting.startsAt);
  const published = meeting.protocol?.status === 'PUBLISHED';
  const followUps = meeting.decisions.filter((d) => d.followUp);
  return (
    <BottomSheet label={t.meetings.kinds[meeting.kind]} onClose={onClose}>
      <div className="max-h-[75dvh] overflow-y-auto">
        <div className="flex items-start justify-between gap-3">
          <h2 className="type-title-2 text-text">{t.meetings.kinds[meeting.kind]}</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label={t.meetings.close}
            className="p-1 text-text-muted"
          >
            <X size={22} />
          </button>
        </div>
        <p className="type-caption mt-1 text-text-muted">{t.meetings.when(date, time)}</p>
        <p className="type-caption text-text-muted">{t.meetings.place(meeting.place)}</p>
        <div className="my-4 border-t border-border" />
        <h3 className="type-body-strong text-text">{t.meetings.topics}</h3>
        <ol className="mt-1">
          {meeting.agenda.map((item, i) => (
            <li key={item.id} className="type-body text-text">
              {i + 1}. {item.title}
            </li>
          ))}
        </ol>
        {published && meeting.decisions.length > 0 && (
          <>
            <h3 className="type-body-strong mt-4 text-text">{t.meetings.decisionsTitle}</h3>
            <ul className="mt-1 flex flex-col gap-3">
              {meeting.decisions.map((decision) => (
                <li key={decision.title}>
                  <p className={`type-micro ${RESULT_TONE[decision.result]}`}>
                    {t.meetings.results[decision.result]}
                  </p>
                  <p className="type-body text-text">{decision.text ?? decision.title}</p>
                </li>
              ))}
            </ul>
          </>
        )}
        {published && followUps.length > 0 && (
          <>
            <h3 className="type-body-strong mt-4 text-text">{t.meetings.followUps}</h3>
            {followUps.map((d) => (
              <p key={d.title} className="type-body mt-1 text-text">
                {d.followUp}
              </p>
            ))}
          </>
        )}
        {meeting.internalVideo && (
          <MeetingRoomLink meetingId={meeting.id} buildingId={buildingId} />
        )}
        <h3 className="type-body-strong mt-4 text-text">{t.meetings.officialProtocol}</h3>
        {published ? (
          <Button
            size="regular"
            className="mt-3"
            onClick={() => openPdf(`/meetings/${meeting.id}/protocol.pdf`).catch(setFileError)}
          >
            <FileText size={18} aria-hidden="true" />
            {t.meetings.viewProtocol}
          </Button>
        ) : (
          <>
            <p className="type-body mt-1 text-text-muted">{t.meetings.protocolPending}</p>
            <p className="type-caption text-text-muted">{t.meetings.protocolPendingText}</p>
          </>
        )}
        {meeting.canManage && !meeting.cancelled && (
          <Link
            to={`/buildings/${buildingId}/community/meetings/${meeting.id}/protocol`}
            className="type-body-strong mt-4 flex items-center gap-1.5 text-action"
          >
            <ClipboardList size={18} aria-hidden="true" />
            {t.meetings.assistant}
          </Link>
        )}
        {fileError ? (
          <div className="mt-2">
            <FormMessage kind="error">{errorMessage(fileError)}</FormMessage>
          </div>
        ) : null}
      </div>
    </BottomSheet>
  );
}
