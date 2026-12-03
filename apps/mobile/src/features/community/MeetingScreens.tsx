import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, Download, FileText, Plus, Sparkles, X } from 'lucide-react';
import { ReactNode, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { Button } from '../../components/Button';
import { FormMessage } from '../../components/FormMessage';
import { TextField } from '../../components/TextField';
import { errorMessage, fieldErrorMessage } from '../../lib/error-message';
import { locale, t } from '../../strings';
import { fetchHome, homeKey } from '../home/home-api';
import { ChatSubLayout } from './ContactsScreens';
import { ConfirmDialog } from './ui';
import {
  AiSuggestion,
  cancelMeeting,
  downloadDocx,
  fetchAiSuggestions,
  fetchProtocol,
  MeetingFormat,
  MeetingKind,
  meetingsKey,
  openPdf,
  planMeeting,
  ProtocolAnswers,
  ProtocolData,
  ProtocolItem,
  publishProtocol,
  roomKey,
  saveProtocol,
  AttendanceMode,
  Majority,
  MAJORITIES,
  quorumOf,
  Round,
  tallyOf,
  Vote,
} from './meetings-api';

function Segmented<T extends string>({
  value,
  options,
  onChange,
  label,
}: {
  value: T;
  options: [T, string][];
  onChange: (value: T) => void;
  label: string;
}) {
  return (
    <div role="radiogroup" aria-label={label} className="flex flex-wrap gap-2">
      {options.map(([key, text]) => (
        <button
          key={key}
          type="button"
          role="radio"
          aria-checked={value === key}
          onClick={() => onChange(key)}
          className={`type-caption-strong h-9 rounded-pill px-3.5 ${value === key ? 'bg-action text-action-text' : 'bg-action-soft text-action'}`}
        >
          {text}
        </button>
      ))}
    </div>
  );
}

function Question({ label, children }: { label: string; children: ReactNode }) {
  return (
    <fieldset className="flex flex-col gap-2">
      <legend className="type-label mb-2 text-text">{label}</legend>
      {children}
    </fieldset>
  );
}

function Area({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <label className="flex flex-col gap-2">
      <span className="type-label text-text">{label}</span>
      <textarea
        value={value}
        maxLength={2000}
        onChange={(event) => onChange(event.target.value)}
        className="type-input min-h-20 rounded-md border border-border-strong bg-surface p-3 text-text outline-none focus:border-action"
      />
    </label>
  );
}

/** „Ново събрание“ (MEET01): kind, date and time, place, format, agenda. */
export function NewMeetingScreen() {
  const { buildingId = '' } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const home = useQuery({ queryKey: homeKey(buildingId), queryFn: () => fetchHome(buildingId) });
  const managed = [
    ...new Map(
      (home.data?.management?.entrances ?? [])
        .filter((e) => e.managedByMe)
        .map((e) => [e.condominiumId, e]),
    ).values(),
  ];
  const [condominiumId, setCondominiumId] = useState<string | undefined>();
  const [kind, setKind] = useState<MeetingKind>('GENERAL');
  const [date, setDate] = useState('');
  const [time, setTime] = useState('18:30');
  const [place, setPlace] = useState('');
  const [format, setFormat] = useState<MeetingFormat>('IN_PERSON');
  const [onlineUrl, setOnlineUrl] = useState('');
  const [internalVideo, setInternalVideo] = useState(true);
  const [chair, setChair] = useState('');
  const [secretary, setSecretary] = useState('');
  const [agenda, setAgenda] = useState(['']);
  // ЗУЕС чл. 13: the invitation is put up at least 7 days before a general meeting. Sooner is
  // allowed only in urgent cases, so it is a warning that the manager reads, not a refusal.
  const daysAhead = date ? (Date.parse(`${date}T${time}`) - Date.now()) / 86_400_000 : null;
  const shortNotice = kind !== 'DISCUSSION' && daysAhead !== null && daysAhead > 0 && daysAhead < 7;
  const create = useMutation({
    mutationFn: () =>
      planMeeting(buildingId, {
        condominiumId: condominiumId ?? managed[0]?.condominiumId,
        kind,
        startsAt: new Date(`${date}T${time}`).toISOString(),
        place: format === 'ONLINE' && internalVideo ? t.videoMeeting.integrated : place,
        format,
        onlineUrl: format === 'IN_PERSON' || internalVideo ? null : onlineUrl,
        internalVideo: format !== 'IN_PERSON' && internalVideo,
        chair: chair || null,
        secretary: secretary || null,
        agenda: agenda.map((a) => a.trim()).filter(Boolean),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: meetingsKey(buildingId) });
      navigate(`/buildings/${buildingId}/community?tab=meetings`, { replace: true });
    },
  });
  const valid =
    date &&
    time &&
    ((format === 'ONLINE' && internalVideo) || place.trim().length >= 2) &&
    agenda.some((a) => a.trim().length >= 2);

  return (
    <ChatSubLayout
      title={t.meetings.newTitle}
      back={`/buildings/${buildingId}/community?tab=meetings`}
    >
      <form
        className="flex flex-1 flex-col gap-4"
        onSubmit={(event) => {
          event.preventDefault();
          if (valid) create.mutate();
        }}
      >
        {managed.length > 1 && (
          <Segmented
            label={t.polls.forEntrance}
            value={condominiumId ?? managed[0]!.condominiumId}
            options={managed.map((e) => [e.condominiumId, t.signals.entrance(e.name)])}
            onChange={setCondominiumId}
          />
        )}
        <Question label={t.meetings.kind}>
          <Segmented
            label={t.meetings.kind}
            value={kind}
            options={(['GENERAL', 'EXTRAORDINARY', 'DISCUSSION'] as const).map((k) => [
              k,
              t.meetings.kinds[k],
            ])}
            onChange={setKind}
          />
          {kind === 'DISCUSSION' && (
            <p className="type-caption text-text-muted">{t.meetings.discussionNote}</p>
          )}
        </Question>
        <div className="grid grid-cols-2 gap-3">
          <TextField
            label={t.meetings.date}
            type="date"
            value={date}
            onChange={(event) => setDate(event.target.value)}
          />
          <TextField
            label={t.meetings.time}
            type="time"
            value={time}
            onChange={(event) => setTime(event.target.value)}
          />
        </div>
        {shortNotice && <p className="type-caption text-warning">{t.meetings.shortNotice}</p>}
        {(format !== 'ONLINE' || !internalVideo) && (
          <TextField
            label={t.meetings.placeLabel}
            placeholder={t.meetings.placePlaceholder}
            value={place}
            onChange={(event) => setPlace(event.target.value)}
          />
        )}
        <Question label={t.meetings.format}>
          <Segmented
            label={t.meetings.format}
            value={format}
            options={(['IN_PERSON', 'HYBRID', 'ONLINE'] as const).map((f) => [
              f,
              t.meetings.formats[f],
            ])}
            onChange={setFormat}
          />
        </Question>
        {format !== 'IN_PERSON' && (
          <>
            <Question label={t.videoMeeting.provider}>
              <Segmented
                label={t.videoMeeting.provider}
                value={internalVideo ? 'INTERNAL' : 'EXTERNAL'}
                options={[
                  ['INTERNAL', t.videoMeeting.integrated],
                  ['EXTERNAL', t.videoMeeting.external],
                ]}
                onChange={(value) => setInternalVideo(value === 'INTERNAL')}
              />
            </Question>
            {internalVideo ? (
              <p className="type-caption text-text-muted">{t.videoMeeting.windowHint}</p>
            ) : (
              <TextField
                label={t.meetings.onlineUrl}
                type="url"
                placeholder="https://"
                value={onlineUrl}
                onChange={(event) => setOnlineUrl(event.target.value)}
              />
            )}
          </>
        )}
        <div className="grid grid-cols-2 gap-3">
          <TextField
            label={t.meetings.chairPlanned}
            value={chair}
            onChange={(event) => setChair(event.target.value)}
          />
          <TextField
            label={t.meetings.secretaryPlanned}
            value={secretary}
            onChange={(event) => setSecretary(event.target.value)}
          />
        </div>
        <Question label={t.meetings.agenda}>
          {agenda.map((item, index) => (
            <div key={index} className="flex items-end gap-2">
              <div className="flex-1">
                <TextField
                  label={t.meetings.agendaItem(index + 1)}
                  value={item}
                  maxLength={200}
                  onChange={(event) =>
                    setAgenda(agenda.map((a, i) => (i === index ? event.target.value : a)))
                  }
                />
              </div>
              {agenda.length > 1 && (
                <button
                  type="button"
                  aria-label={t.meetings.removeAgenda(index + 1)}
                  onClick={() => setAgenda(agenda.filter((_, i) => i !== index))}
                  className="mb-3 p-1.5 text-text-muted"
                >
                  <X size={20} />
                </button>
              )}
            </div>
          ))}
          {agenda.length < 15 && (
            <button
              type="button"
              onClick={() => setAgenda([...agenda, ''])}
              className="type-body-strong flex items-center gap-1.5 self-start text-action"
            >
              <Plus size={18} aria-hidden="true" />
              {t.meetings.addAgenda}
            </button>
          )}
        </Question>
        <p className="type-caption text-text-muted">{t.meetings.announceNote}</p>
        {create.isError && (
          <FormMessage kind="error">{fieldErrorMessage(create.error)}</FormMessage>
        )}
        <Button type="submit" className="mt-auto" disabled={!valid} loading={create.isPending}>
          {t.meetings.create}
        </Button>
      </form>
    </ChatSubLayout>
  );
}

/** The protocol assistant (MEET03–MEET05): questions in, an editable protocol out. */
export function ProtocolScreen() {
  const { buildingId = '', meetingId = '' } = useParams();
  const query = useQuery({
    queryKey: ['community', buildingId, 'protocol', meetingId],
    queryFn: () => fetchProtocol(meetingId),
    refetchInterval: 10_000,
  });
  const back = `/buildings/${buildingId}/community?tab=meetings`;
  return (
    <ChatSubLayout title={t.meetings.assistantTitle} back={back}>
      {query.isError && <FormMessage kind="error">{errorMessage(query.error)}</FormMessage>}
      {query.data && (
        <ProtocolForm key={query.data.meeting.id} data={query.data} buildingId={buildingId} />
      )}
    </ChatSubLayout>
  );
}

function blankItem(id: string): ProtocolItem {
  return {
    agendaItemId: id,
    discussed: true,
    summary: '',
    proposal: '',
    voted: false,
    votesFor: null,
    votesAgainst: null,
    votesAbstain: null,
    result: 'NO_DECISION',
    followUp: '',
  };
}

function ProtocolForm({ data, buildingId }: { data: ProtocolData; buildingId: string }) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const meeting = data.meeting;
  const discussion = meeting.kind === 'DISCUSSION';
  const published = data.info?.status === 'PUBLISHED';
  const readOnly = published || meeting.cancelled;
  const roomNeedsEnd = meeting.internalVideo && !meeting.roomEndedAt;
  const [fileError, setFileError] = useState<unknown>(null);
  const [form, setForm] = useState<ProtocolAnswers>(
    () =>
      data.answers ?? {
        chair: meeting.chair ?? '',
        secretary: meeting.secretary ?? '',
        present: 0,
        representedUnits: 0,
        proxies: false,
        proxiesCount: 0,
        proxiesNote: '',
        notes: '',
        items: meeting.agenda.map((item) => blankItem(item.id)),
      },
  );
  const refresh = (result: ProtocolData) => {
    queryClient.setQueryData(['community', buildingId, 'protocol', meeting.id], result);
    queryClient.invalidateQueries({ queryKey: meetingsKey(buildingId) });
    queryClient.invalidateQueries({ queryKey: roomKey(meeting.id) });
  };
  const save = useMutation({
    mutationFn: () => saveProtocol(meeting.id, clean(form)),
    onSuccess: refresh,
  });
  const publish = useMutation({
    mutationFn: async () => {
      // Include the final edits made since the last manual draft save.
      const saved = await saveProtocol(meeting.id, clean(form));
      refresh(saved);
      return publishProtocol(meeting.id);
    },
    onSuccess: refresh,
  });
  const cancel = useMutation({
    mutationFn: () => cancelMeeting(meeting.id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: meetingsKey(buildingId) });
      navigate(`/buildings/${buildingId}/community?tab=meetings`, { replace: true });
    },
  });
  const [confirming, setConfirming] = useState<'publish' | 'cancel' | null>(null);
  const setItem = (index: number, change: Partial<ProtocolItem>) =>
    setForm({
      ...form,
      items: form.items.map((item, i) => (i === index ? { ...item, ...change } : item)),
    });
  const number = (text: string) => Math.max(0, Number(text.replace(/\D/g, '').slice(0, 6) || 0));

  // Attendance and votes by unit (ЗУЕС чл. 15-17): optional, summed by ideal parts.
  const units = data.units ?? [];
  const shares = Object.fromEntries(units.map((u) => [u.id, u.idealParts ?? 0]));
  const attendance = form.attendance ?? [];
  const present = attendance.map((a) => a.unitId);
  const round = form.round ?? 'FIRST';
  const quorum = quorumOf(shares, present, round, data.dominantOwner);
  const pct = (value: number) => `${value.toLocaleString(locale, { maximumFractionDigits: 3 })} %`;
  const unitName = (u: ProtocolData['units'][number]) => t.finance.unitLabel(u.number, u.entrance);
  const setMode = (unitId: string, mode: AttendanceMode | 'NONE') => {
    const rest = attendance.filter((a) => a.unitId !== unitId);
    const next = mode === 'NONE' ? rest : [...rest, { unitId, mode }];
    setForm({ ...form, attendance: next, representedUnits: next.length });
  };
  const setUnitVote = (index: number, unitId: string, vote: Vote | 'NONE') => {
    const item = form.items[index]!;
    const votes = { ...(item.unitVotes ?? {}) };
    if (vote === 'NONE') delete votes[unitId];
    else votes[unitId] = vote;
    const count = (v: Vote) => Object.values(votes).filter((x) => x === v).length;
    const result = tallyOf(shares, present, votes, item.majority ?? 'OVER_50_PRESENT');
    setItem(index, {
      unitVotes: votes,
      votesFor: count('FOR'),
      votesAgainst: count('AGAINST'),
      votesAbstain: count('ABSTAIN'),
      result: result.passes ? 'ACCEPTED' : 'REJECTED',
    });
  };

  return (
    <div className="flex flex-col gap-4">
      <p className="type-body text-text-muted">{t.meetings.assistantHint}</p>
      {data.info && (
        <p className="type-caption text-text-muted">
          {t.meetings.status(data.info.version, data.info.authorName)}
        </p>
      )}
      {meeting.cancelled && <FormMessage kind="error">{t.meetings.cancelled}</FormMessage>}
      {published && <FormMessage kind="success">{t.meetings.readOnly}</FormMessage>}
      <fieldset disabled={readOnly || publish.isPending} className="flex flex-col gap-4">
        <TextField
          label={t.meetings.chair}
          value={form.chair}
          onChange={(event) => setForm({ ...form, chair: event.target.value })}
        />
        <TextField
          label={t.meetings.secretary}
          value={form.secretary}
          onChange={(event) => setForm({ ...form, secretary: event.target.value })}
        />
        <div className="grid grid-cols-2 gap-3">
          <TextField
            label={t.meetings.present}
            inputMode="numeric"
            value={String(form.present)}
            onChange={(event) => setForm({ ...form, present: number(event.target.value) })}
          />
          <TextField
            label={t.meetings.represented(data.totalUnits)}
            inputMode="numeric"
            value={String(form.representedUnits)}
            onChange={(event) =>
              setForm({
                ...form,
                representedUnits: Math.min(data.totalUnits, number(event.target.value)),
              })
            }
          />
        </div>
        {!discussion && units.length > 0 && (
          <Question label={t.meetings.attendanceTitle}>
            <p className="type-caption text-text-muted">{t.meetings.attendanceHint}</p>
            <Segmented
              label={t.meetings.round}
              value={round}
              options={(['FIRST', 'AFTER_HOUR', 'NEXT_DAY'] as const).map(
                (r) => [r, t.meetings.rounds[r]] as [Round, string],
              )}
              onChange={(v) => setForm({ ...form, round: v })}
            />
            <ul className="flex flex-col divide-y divide-border">
              {units.map((u) => (
                <li key={u.id} className="flex items-center gap-3 py-2">
                  <span className="min-w-0 flex-1">
                    <span className="type-body block text-text">{unitName(u)}</span>
                    <span className="type-caption block text-text-muted">
                      {u.idealParts != null ? pct(u.idealParts) : t.meetings.noIdealParts}
                    </span>
                  </span>
                  <select
                    aria-label={unitName(u)}
                    value={attendance.find((a) => a.unitId === u.id)?.mode ?? 'NONE'}
                    onChange={(e) => setMode(u.id, e.target.value as AttendanceMode | 'NONE')}
                    className="type-caption h-10 rounded-md border border-border-strong bg-surface px-2 text-text"
                  >
                    {(['NONE', 'IN_PERSON', 'PROXY', 'ONLINE'] as const).map((m) => (
                      <option key={m} value={m}>
                        {t.meetings.attendanceMode[m]}
                      </option>
                    ))}
                  </select>
                </li>
              ))}
            </ul>
            {attendance.length > 0 && (
              <p
                className={`type-caption-strong ${quorum.reached ? 'text-success' : 'text-danger'}`}
                role="status"
              >
                {t.meetings.quorumLine(pct(quorum.represented), pct(quorum.needed), quorum.reached)}
              </p>
            )}
            {data.dominantOwner && round === 'FIRST' && (
              <p className="type-caption text-text-muted">{t.meetings.dominantOwner}</p>
            )}
          </Question>
        )}
        <Question label={t.meetings.proxies}>
          <Segmented
            label={t.meetings.proxies}
            value={form.proxies ? 'yes' : 'no'}
            options={[
              ['yes', t.meetings.yes],
              ['no', t.meetings.no],
            ]}
            onChange={(v) => setForm({ ...form, proxies: v === 'yes' })}
          />
          {form.proxies && (
            <div className="flex flex-col gap-3">
              <TextField
                label={t.meetings.proxiesCount}
                inputMode="numeric"
                className="max-w-40"
                value={String(form.proxiesCount)}
                onChange={(event) => setForm({ ...form, proxiesCount: number(event.target.value) })}
              />
              {/* Free text for the protocol: who authorised whom. Not a file upload. */}
              <TextField
                label={t.meetings.proxiesNote}
                placeholder={t.meetings.proxiesNotePlaceholder}
                value={form.proxiesNote ?? ''}
                onChange={(event) => setForm({ ...form, proxiesNote: event.target.value })}
              />
            </div>
          )}
        </Question>

        {meeting.agenda.map((agendaItem, index) => {
          const item =
            form.items.find((i) => i.agendaItemId === agendaItem.id) ?? blankItem(agendaItem.id);
          const itemIndex = form.items.findIndex((i) => i.agendaItemId === agendaItem.id);
          const hasProposal = Boolean(item.proposal?.trim());
          return (
            <section
              key={agendaItem.id}
              className="flex flex-col gap-3 rounded-xl bg-action-soft/50 p-4"
            >
              <h3 className="type-title-3 text-text">
                {t.meetings.item(index + 1, agendaItem.title)}
              </h3>
              <Question label={t.meetings.discussed}>
                <Segmented
                  label={t.meetings.discussed}
                  value={item.discussed ? 'yes' : 'no'}
                  options={[
                    ['yes', t.meetings.yes],
                    ['no', t.meetings.no],
                  ]}
                  onChange={(v) =>
                    setItem(
                      itemIndex,
                      v === 'yes'
                        ? { discussed: true, result: 'NO_DECISION' }
                        : { discussed: false, voted: false, result: 'POSTPONED' },
                    )
                  }
                />
              </Question>
              {!item.discussed ? (
                <Question label={t.meetings.notDiscussed}>
                  <Segmented
                    label={t.meetings.notDiscussed}
                    value={item.result === 'POSTPONED' ? 'POSTPONED' : 'NO_DECISION'}
                    options={[
                      ['POSTPONED', t.meetings.postponed],
                      ['NO_DECISION', t.meetings.notReached],
                    ]}
                    onChange={(v) => setItem(itemIndex, { result: v })}
                  />
                </Question>
              ) : (
                <>
                  <Area
                    label={t.meetings.summary}
                    value={item.summary ?? ''}
                    onChange={(v) => setItem(itemIndex, { summary: v })}
                  />
                  <Question label={t.meetings.proposalQuestion}>
                    <Segmented
                      label={t.meetings.proposalQuestion}
                      value={item.proposal !== null ? 'yes' : 'no'}
                      options={[
                        ['yes', t.meetings.yes],
                        ['no', t.meetings.no],
                      ]}
                      onChange={(v) =>
                        setItem(
                          itemIndex,
                          v === 'yes'
                            ? { proposal: '' }
                            : { proposal: null, voted: false, result: 'NO_DECISION' },
                        )
                      }
                    />
                  </Question>
                  {item.proposal !== null && (
                    <>
                      <Area
                        label={t.meetings.proposal}
                        value={item.proposal}
                        onChange={(v) => setItem(itemIndex, { proposal: v })}
                      />
                      {discussion ? (
                        <p className="type-caption text-text-muted">
                          {t.meetings.noVotesInDiscussion}
                        </p>
                      ) : (
                        <Question label={t.meetings.votedQuestion}>
                          <Segmented
                            label={t.meetings.votedQuestion}
                            value={item.voted ? 'yes' : 'no'}
                            options={[
                              ['yes', t.meetings.yes],
                              ['no', t.meetings.no],
                            ]}
                            onChange={(v) =>
                              setItem(
                                itemIndex,
                                v === 'yes'
                                  ? {
                                      voted: true,
                                      votesFor: 0,
                                      votesAgainst: 0,
                                      votesAbstain: 0,
                                      result: 'ACCEPTED',
                                    }
                                  : {
                                      voted: false,
                                      votesFor: null,
                                      votesAgainst: null,
                                      votesAbstain: null,
                                      result: 'NO_DECISION',
                                    },
                              )
                            }
                          />
                        </Question>
                      )}
                    </>
                  )}
                  {item.voted && hasProposal ? (
                    <>
                      <div className="grid grid-cols-3 items-end gap-2">
                        <TextField
                          label={t.meetings.votesFor}
                          inputMode="numeric"
                          value={String(item.votesFor ?? 0)}
                          onChange={(event) =>
                            setItem(itemIndex, { votesFor: number(event.target.value) })
                          }
                        />
                        <TextField
                          label={t.meetings.votesAgainst}
                          inputMode="numeric"
                          value={String(item.votesAgainst ?? 0)}
                          onChange={(event) =>
                            setItem(itemIndex, { votesAgainst: number(event.target.value) })
                          }
                        />
                        <TextField
                          label={t.meetings.votesAbstain}
                          inputMode="numeric"
                          value={String(item.votesAbstain ?? 0)}
                          onChange={(event) =>
                            setItem(itemIndex, { votesAbstain: number(event.target.value) })
                          }
                        />
                      </div>
                      {attendance.length > 0 && (
                        <Question label={t.meetings.majority}>
                          <select
                            aria-label={t.meetings.majority}
                            value={item.majority ?? 'OVER_50_PRESENT'}
                            onChange={(e) => {
                              const majority = e.target.value as Majority;
                              const result = tallyOf(
                                shares,
                                present,
                                item.unitVotes ?? {},
                                majority,
                              );
                              setItem(itemIndex, {
                                majority,
                                result: result.passes ? 'ACCEPTED' : 'REJECTED',
                              });
                            }}
                            className="type-body h-(--control-height) w-full min-w-0 rounded-md border border-border-strong bg-surface px-3 text-text"
                          >
                            {MAJORITIES.map((m) => (
                              <option key={m} value={m}>
                                {t.meetings.majorities[m]}
                              </option>
                            ))}
                          </select>
                          <ul className="flex flex-col divide-y divide-border">
                            {units
                              .filter((u) => present.includes(u.id))
                              .map((u) => (
                                <li key={u.id} className="flex items-center gap-3 py-2">
                                  <span className="type-body min-w-0 flex-1 text-text">
                                    {unitName(u)}
                                  </span>
                                  <select
                                    aria-label={unitName(u)}
                                    value={item.unitVotes?.[u.id] ?? 'NONE'}
                                    onChange={(e) =>
                                      setUnitVote(itemIndex, u.id, e.target.value as Vote | 'NONE')
                                    }
                                    className="type-caption h-10 rounded-md border border-border-strong bg-surface px-2 text-text"
                                  >
                                    {(['NONE', 'FOR', 'AGAINST', 'ABSTAIN'] as const).map((v) => (
                                      <option key={v} value={v}>
                                        {t.meetings.unitVote[v]}
                                      </option>
                                    ))}
                                  </select>
                                </li>
                              ))}
                          </ul>
                          {(() => {
                            const r = tallyOf(
                              shares,
                              present,
                              item.unitVotes ?? {},
                              item.majority ?? 'OVER_50_PRESENT',
                            );
                            return (
                              <p className="type-caption-strong text-text" role="status">
                                {t.meetings.tallyLine(
                                  pct(r.for),
                                  pct(r.against),
                                  pct(r.abstain),
                                  r.passes,
                                )}
                              </p>
                            );
                          })()}
                        </Question>
                      )}
                      <Question label={t.meetings.outcome}>
                        <Segmented
                          label={t.meetings.outcome}
                          value={item.result}
                          options={[
                            ['ACCEPTED', t.meetings.results.ACCEPTED],
                            ['REJECTED', t.meetings.results.REJECTED],
                          ]}
                          onChange={(v) => setItem(itemIndex, { result: v })}
                        />
                      </Question>
                    </>
                  ) : (
                    <Question label={t.meetings.noVoteOutcome}>
                      <Segmented
                        label={t.meetings.noVoteOutcome}
                        value={item.result === 'POSTPONED' ? 'POSTPONED' : 'NO_DECISION'}
                        options={[
                          ['NO_DECISION', t.meetings.results.NO_DECISION],
                          ['POSTPONED', t.meetings.results.POSTPONED],
                        ]}
                        onChange={(v) => setItem(itemIndex, { result: v })}
                      />
                    </Question>
                  )}
                  <Area
                    label={t.meetings.followUp}
                    value={item.followUp ?? ''}
                    onChange={(v) => setItem(itemIndex, { followUp: v })}
                  />
                </>
              )}
            </section>
          );
        })}
        <Area
          label={t.meetings.notes}
          value={form.notes ?? ''}
          onChange={(v) => setForm({ ...form, notes: v })}
        />
      </fieldset>

      {!readOnly && (
        <AiEditor
          meetingId={meeting.id}
          form={clean(form)}
          titleOf={(id) => meeting.agenda.find((a) => a.id === id)?.title ?? ''}
          onApply={(s) =>
            s.agendaItemId === null
              ? setForm((f) => ({ ...f, notes: s.suggestion }))
              : setForm((f) => ({
                  ...f,
                  items: f.items.map((item) =>
                    item.agendaItemId === s.agendaItemId
                      ? { ...item, [s.field]: s.suggestion }
                      : item,
                  ),
                }))
          }
        />
      )}

      {save.isSuccess && !published && (
        <FormMessage kind="success">{t.meetings.saved(save.data.info!.version)}</FormMessage>
      )}
      {publish.isSuccess && <FormMessage kind="success">{t.meetings.published}</FormMessage>}
      {save.isError || publish.isError || cancel.isError || fileError ? (
        <FormMessage kind="error">
          {fieldErrorMessage(save.error ?? publish.error ?? cancel.error ?? fileError)}
        </FormMessage>
      ) : null}
      <div className="flex flex-col gap-3 pb-4">
        {!readOnly && (
          <Button
            loading={save.isPending}
            disabled={
              form.chair.trim().length < 2 ||
              form.secretary.trim().length < 2 ||
              publish.isPending ||
              cancel.isPending
            }
            onClick={() => save.mutate()}
          >
            {t.meetings.saveDraft}
          </Button>
        )}
        {data.info && (
          <div className="grid grid-cols-2 gap-3">
            <Button
              variant="secondary"
              size="regular"
              onClick={() => openPdf(`/meetings/${meeting.id}/protocol.pdf`).catch(setFileError)}
            >
              <FileText size={18} aria-hidden="true" />
              {t.meetings.viewPdf}
            </Button>
            <Button
              variant="secondary"
              size="regular"
              onClick={() =>
                downloadDocx(meeting.id, `protokol-${meeting.startsAt.slice(0, 10)}.docx`).catch(
                  setFileError,
                )
              }
            >
              <Download size={18} aria-hidden="true" />
              {t.meetings.downloadDocx}
            </Button>
          </div>
        )}
        {data.info && !readOnly && (
          <>
            <Button
              variant="secondary"
              disabled={!meeting.past || roomNeedsEnd || save.isPending || cancel.isPending}
              loading={publish.isPending}
              onClick={() => setConfirming('publish')}
            >
              {t.meetings.publish}
            </Button>
            {roomNeedsEnd && (
              <Link
                to={`/buildings/${buildingId}/community/meetings/${meeting.id}/room`}
                className="type-link text-center text-action"
              >
                {t.meetings.endVideoFirst}
              </Link>
            )}
            {!meeting.past && (
              <p className="type-caption text-center text-text-muted">{t.meetings.publishAfter}</p>
            )}
          </>
        )}
        {!meeting.past && meeting.upcoming && !readOnly && (
          <button
            type="button"
            onClick={() => setConfirming('cancel')}
            className="type-link mx-auto py-2 text-danger"
          >
            {t.meetings.cancel}
          </button>
        )}
      </div>
      {confirming && (
        <ConfirmDialog
          title={confirming === 'publish' ? t.meetings.publish : t.meetings.cancel}
          text={confirming === 'publish' ? t.meetings.publishConfirm : t.meetings.cancelConfirm}
          confirm={confirming === 'publish' ? t.meetings.publish : t.meetings.cancel}
          busy={publish.isPending || cancel.isPending}
          onConfirm={() => {
            if (confirming === 'publish') publish.mutate();
            else cancel.mutate();
            setConfirming(null);
          }}
          onCancel={() => setConfirming(null)}
        />
      )}
    </div>
  );
}

/**
 * „Изглади текста“ (MEET06): Gemini rewords what the manager wrote; the server checks every
 * suggestion (no new numbers, names or decisions) and saves nothing. Each one is accepted on its
 * own, into the form; the draft is saved with the usual button.
 */
function AiEditor({
  meetingId,
  form,
  titleOf,
  onApply,
}: {
  meetingId: string;
  form: ProtocolAnswers;
  titleOf: (agendaItemId: string) => string;
  onApply: (suggestion: AiSuggestion) => void;
}) {
  const [left, setLeft] = useState<AiSuggestion[] | null>(null);
  const ask = useMutation({
    mutationFn: () => fetchAiSuggestions(meetingId, form),
    onSuccess: (result) => setLeft(result.suggestions),
  });
  const take = (s: AiSuggestion) => {
    onApply(s);
    setLeft((all) => all?.filter((x) => x !== s) ?? null);
  };
  const place = (s: AiSuggestion) =>
    s.agendaItemId === null
      ? t.meetings.notes
      : `${titleOf(s.agendaItemId)} · ${t.meetings.aiField[s.field]}`;

  return (
    <section className="flex flex-col gap-3 rounded-xl bg-action-soft p-4">
      <div className="flex items-start gap-3">
        <Sparkles size={20} className="mt-0.5 shrink-0 text-action" aria-hidden="true" />
        <div className="min-w-0 flex-1">
          <p className="type-body-strong text-text">{t.meetings.aiTitle}</p>
          <p className="type-caption text-text-muted">{t.meetings.aiHint}</p>
        </div>
      </div>
      <Button
        variant="secondary"
        size="regular"
        loading={ask.isPending}
        onClick={() => ask.mutate()}
      >
        {t.meetings.aiRun}
      </Button>
      {ask.isError && <FormMessage kind="error">{fieldErrorMessage(ask.error)}</FormMessage>}
      {ask.isSuccess && ask.data.dropped > 0 && (
        <p className="type-caption text-text-muted">{t.meetings.aiDropped(ask.data.dropped)}</p>
      )}
      {left && left.length === 0 && ask.isSuccess && (
        <p className="type-caption text-text-muted">{t.meetings.aiNothing}</p>
      )}
      {left && left.length > 1 && (
        <button
          type="button"
          onClick={() => left.forEach(take)}
          className="type-link self-start text-action"
        >
          {t.meetings.aiTakeAll(left.length)}
        </button>
      )}
      {left?.map((s) => (
        <article key={`${s.agendaItemId}-${s.field}`} className="rounded-lg bg-surface p-3">
          <p className="type-caption-strong text-text-muted">{place(s)}</p>
          <p className="type-caption mt-1 text-text-muted line-through decoration-1">
            {s.original}
          </p>
          <p className="type-body mt-1 text-text">{s.suggestion}</p>
          <div className="mt-2 flex gap-4">
            <button
              type="button"
              onClick={() => take(s)}
              className="type-caption-strong inline-flex items-center gap-1 text-action"
            >
              <Check size={16} aria-hidden="true" />
              {t.meetings.aiTake}
            </button>
            <button
              type="button"
              onClick={() => setLeft((all) => all?.filter((x) => x !== s) ?? null)}
              className="type-caption-strong text-text-muted"
            >
              {t.meetings.aiKeep}
            </button>
          </div>
        </article>
      ))}
    </section>
  );
}

/** Empty optional texts go to the server as nothing, not as empty strings. */
function clean(form: ProtocolAnswers): ProtocolAnswers {
  const text = (value: string | null) => (value && value.trim() ? value.trim() : null);
  return {
    ...form,
    proxiesNote: text(form.proxiesNote),
    notes: text(form.notes),
    proxiesCount: form.proxies ? form.proxiesCount : 0,
    items: form.items.map((item) => ({
      ...item,
      summary: text(item.summary),
      proposal: text(item.proposal),
      followUp: text(item.followUp),
    })),
  };
}
