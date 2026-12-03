import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  GridLayout,
  LiveKitRoom,
  ParticipantTile,
  PreJoin,
  RoomAudioRenderer,
  TrackToggle,
  useLocalParticipant,
  useParticipantAttributes,
  useParticipants,
  useTracks,
  useTrackRefContext,
  type LocalUserChoices,
} from '@livekit/components-react';
import { Track, type Participant } from 'livekit-client';
import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
} from 'react';
import {
  ArrowLeft,
  CalendarDays,
  Check,
  Hand,
  MessageCircle,
  ListOrdered,
  LogOut,
  ShieldCheck,
  Users,
  Video,
  VideoOff,
} from 'lucide-react';
import logo from '../../assets/brand/logo.png';
import { Link, useParams } from 'react-router';
import '@livekit/components-styles';
import './meeting-room.css';
import { Button } from '../../components/Button';
import { FormMessage } from '../../components/FormMessage';
import { errorMessage } from '../../lib/error-message';
import { ApiRequestError } from '../../lib/api-client';
import { t } from '../../strings';
import { useAuth } from '../auth/auth-context';
import { ConfirmDialog } from './ui';
import { roomDate } from './MeetingRoomLink';
import { chatKey, fetchConversations } from './chat-api';
import { MeetingConversation } from './ConversationScreen';
import { createPortal } from 'react-dom';
import {
  endMeetingRoom,
  fetchMeetingRoom,
  joinMeetingRoom,
  meetingsKey,
  roomKey,
  startMeetingRoom,
} from './meetings-api';

export default function MeetingRoomScreen() {
  const { buildingId = '', meetingId = '' } = useParams();
  const auth = useAuth();
  const cache = useQueryClient();
  const room = useQuery({
    queryKey: roomKey(meetingId),
    queryFn: () => fetchMeetingRoom(meetingId),
    // Slow background status checks after a failure; the media connection is independent.
    refetchInterval: (query) => (query.state.error ? 15000 : 3000),
    retry: false,
  });
  const [choices, setChoices] = useState<LocalUserChoices | null>(null);
  const [inCall, setInCall] = useState(false);
  const [disconnected, setDisconnected] = useState(false);
  const [mediaError, setMediaError] = useState(false);
  const [ending, setEnding] = useState(false);
  const join = useMutation({
    mutationFn: () => joinMeetingRoom(meetingId),
    onSuccess: () => {
      setInCall(true);
      setDisconnected(false);
      setMediaError(false);
    },
  });
  const action = useMutation({
    mutationFn: (kind: 'start' | 'end') =>
      kind === 'start' ? startMeetingRoom(meetingId) : endMeetingRoom(meetingId),
    onSuccess: (data) => {
      cache.setQueryData(roomKey(meetingId), data);
      setEnding(false);
    },
    onSettled: () => {
      void cache.invalidateQueries({ queryKey: roomKey(meetingId) });
      void cache.invalidateQueries({ queryKey: meetingsKey(buildingId) });
    },
  });
  const resetJoin = join.reset;
  // A temporary status failure must not destroy a healthy LiveKit connection.
  const accessLost =
    room.isError &&
    room.error instanceof ApiRequestError &&
    [401, 403, 404].includes(room.error.status);
  useEffect(() => {
    if (accessLost && inCall) {
      setInCall(false);
      resetJoin();
      setDisconnected(true);
    }
  }, [accessLost, inCall, resetJoin]);
  const data = room.data;
  const terminal = data?.state === 'ENDED' || data?.state === 'CANCELLED';
  const connected = inCall && !!join.data && !terminal && !accessLost;
  // The status is polled every 3 s and each answer carries a new serverNow, so this screen
  // re-renders often. LiveKit restarts the preview camera (PreJoin) or calls connect() again
  // (LiveKitRoom) whenever a callback or media option changes identity, so all of them stay stable.
  const refetchRoom = room.refetch;
  const leave = useCallback(() => {
    setInCall(false);
    resetJoin();
    setDisconnected(true);
    void refetchRoom();
  }, [resetJoin, refetchRoom]);
  const onMediaError = useCallback(() => setMediaError(true), []);
  const fullName = auth.user?.fullName ?? '';
  const preJoinDefaults = useMemo(
    () => ({ username: fullName, audioEnabled: false, videoEnabled: false }),
    [fullName],
  );
  const audioOptions = useMemo(
    () => (choices?.audioEnabled ? { deviceId: choices.audioDeviceId } : false),
    [choices],
  );
  const videoOptions = useMemo(
    () => (choices?.videoEnabled ? { deviceId: choices.videoDeviceId } : false),
    [choices],
  );
  return (
    <div className="meeting-room min-h-dvh bg-bg text-text" data-in-call={connected}>
      <header className="meeting-header">
        <Link
          className="meeting-back"
          aria-label={t.common.back}
          to={`/buildings/${buildingId}/community?tab=meetings`}
        >
          <ArrowLeft size={19} aria-hidden="true" />
          <span>{t.common.back}</span>
        </Link>
        <div className="meeting-brand">
          <img src={logo} alt="" width={40} height={40} />
          <div>
            <span className="meeting-brand-name">HomEvolve</span>
            <h1 className="type-title-2 text-action">{t.videoMeeting.title}</h1>
          </div>
        </div>
      </header>
      <main className="meeting-layout">
        <section className="meeting-main-card">
          {room.isPending && <p role="status">{t.common.loading}</p>}
          {room.isError && <FormMessage kind="error">{errorMessage(room.error)}</FormMessage>}
          {join.isError && <FormMessage kind="error">{errorMessage(join.error)}</FormMessage>}
          {mediaError && <FormMessage kind="error">{t.videoMeeting.mediaError}</FormMessage>}
          {disconnected && !terminal && (
            <p role="status" className="meeting-notice">
              {t.videoMeeting.disconnected}
            </p>
          )}
          {data && (
            <>
              <div className="meeting-session-info">
                <span className={`meeting-status ${data.state === 'LIVE' ? 'is-live' : ''}`}>
                  <span className="meeting-status-dot" />
                  {terminal
                    ? data.state === 'CANCELLED'
                      ? t.videoMeeting.cancelled
                      : t.videoMeeting.ended
                    : data.state === 'LIVE'
                      ? t.videoMeeting.live
                      : t.videoMeeting.waitingLabel}
                </span>
                <p className="meeting-date">
                  <CalendarDays size={16} aria-hidden="true" />
                  {t.videoMeeting.startsAt(roomDate(data.startsAt))}
                </p>
              </div>
              {!terminal && <MeetingChatLink buildingId={data.buildingId} />}
              {!terminal && data.state === 'WAITING' && (
                <p className="meeting-notice meeting-waiting">
                  <span className="meeting-desktop-copy">{t.videoMeeting.waiting}</span>
                  <span className="meeting-mobile-copy">{t.videoMeeting.waitingShort}</span>
                </p>
              )}
              {!data.configured && !terminal && <p role="status">{t.videoMeeting.notConfigured}</p>}
              {data.state === 'SCHEDULED' && (
                <p className="meeting-notice">
                  {t.videoMeeting.availableAt(roomDate(data.opensAt))}
                </p>
              )}
              {terminal && (
                <div className="meeting-finished" aria-hidden="true">
                  <VideoOff size={40} strokeWidth={1.5} />
                </div>
              )}
              {connected ? (
                <LiveKitRoom
                  key={join.data!.token}
                  serverUrl={join.data!.url}
                  token={join.data!.token}
                  audio={audioOptions}
                  video={videoOptions}
                  onDisconnected={leave}
                  onError={onMediaError}
                  onMediaDeviceFailure={onMediaError}
                  data-lk-theme="default"
                >
                  <CallContent onLeave={leave} />
                </LiveKitRoom>
              ) : (
                data.canJoin &&
                !room.isError &&
                !join.isPending && (
                  <div
                    className="meeting-prejoin"
                    data-lk-theme="default"
                    style={avatarStyle(auth.user?.fullName ?? '')}
                  >
                    <div className="meeting-section-heading">
                      <h2 className="type-title-2">{t.videoMeeting.preview}</h2>
                      <p>{t.videoMeeting.previewHint}</p>
                    </div>
                    <div className="meeting-preview-wrap">
                      <span className="meeting-preview-tag">
                        <Video size={14} aria-hidden="true" />
                        {t.videoMeeting.previewTag}
                      </span>
                      <label htmlFor="username" className="sr-only">
                        {t.profile.name}
                      </label>
                      <PreJoin
                        defaults={preJoinDefaults}
                        persistUserChoices={false}
                        joinLabel={disconnected ? t.videoMeeting.retry : t.videoMeeting.join}
                        userLabel={t.profile.name}
                        micLabel={t.videoMeeting.microphone}
                        camLabel={t.videoMeeting.camera}
                        onSubmit={(values) => {
                          setChoices(values);
                          join.mutate();
                        }}
                        onError={onMediaError}
                      />
                    </div>
                  </div>
                )
              )}
              {join.isPending && (
                <p role="status" className="meeting-notice">
                  {t.videoMeeting.loading}
                </p>
              )}
            </>
          )}
          <div className="meeting-privacy">
            <ShieldCheck size={18} aria-hidden="true" />
            <p>{t.videoMeeting.privacy}</p>
          </div>
        </section>
        <aside className="meeting-sidebar">
          <section className="meeting-side-card">
            <div className="meeting-card-heading">
              <span className="meeting-icon-box">
                <ListOrdered size={21} aria-hidden="true" />
              </span>
              <div>
                <h2 className="type-title-3">{t.videoMeeting.agenda}</h2>
                <p>{t.videoMeeting.agendaHint}</p>
              </div>
            </div>
            <ol className="meeting-agenda">
              {data?.agenda.map((item, i) => (
                <li key={i}>
                  <span className="meeting-agenda-number" aria-hidden="true">
                    {String(i + 1).padStart(2, '0')}
                  </span>
                  <span>{item}</span>
                </li>
              ))}
            </ol>
          </section>
          {data?.canHost && (!terminal || action.isError) && (
            <section className="meeting-side-card">
              <div className="meeting-card-heading">
                <span className="meeting-icon-box">
                  <ShieldCheck size={21} aria-hidden="true" />
                </span>
                <div>
                  <h2 className="type-title-3">{t.videoMeeting.hostTools}</h2>
                  <p>{t.videoMeeting.hostHint}</p>
                </div>
              </div>
              {!terminal && data.state !== 'LIVE' && (
                <Button
                  size="regular"
                  className="meeting-host-start"
                  disabled={!data.canJoin || Date.parse(data.serverNow) < Date.parse(data.startsAt)}
                  loading={action.isPending}
                  onClick={() => action.mutate('start')}
                >
                  <Video size={18} aria-hidden="true" />
                  {t.videoMeeting.start}
                </Button>
              )}
              <button
                className="meeting-end"
                disabled={action.isPending}
                onClick={() => setEnding(true)}
              >
                <LogOut size={17} aria-hidden="true" />
                {t.videoMeeting.end}
              </button>
            </section>
          )}
          {action.isError && <FormMessage kind="error">{errorMessage(action.error)}</FormMessage>}
        </aside>
      </main>
      {ending && (
        <ConfirmDialog
          title={t.videoMeeting.endConfirm}
          text={t.videoMeeting.endHint}
          confirm={t.videoMeeting.end}
          busy={action.isPending}
          onCancel={() => setEnding(false)}
          onConfirm={() => action.mutate('end')}
        />
      )}
    </div>
  );
}

/** The video room remains mounted behind the chat dialog. */
function MeetingChatLink({ buildingId }: { buildingId: string }) {
  const [open, setOpen] = useState(false);
  const chats = useQuery({
    queryKey: chatKey(buildingId),
    queryFn: () => fetchConversations(buildingId),
  });
  const general = chats.data?.find((chat) => chat.kind === 'BUILDING');
  return (
    <div className="meeting-chat-shortcut">
      <button
        type="button"
        aria-haspopup="dialog"
        aria-expanded={open}
        onClick={() => setOpen(true)}
      >
        <MessageCircle size={19} aria-hidden="true" />
        <span>{t.videoMeeting.buildingChat}</span>
      </button>
      <p>{t.videoMeeting.chatHint}</p>
      {open && (
        <MeetingChatPanel onClose={() => setOpen(false)}>
          {general ? (
            <MeetingConversation
              buildingId={buildingId}
              conversationId={general.id}
              onClose={() => setOpen(false)}
            />
          ) : (
            <div className="p-5">
              <button className="type-link mb-4 text-action" onClick={() => setOpen(false)}>
                {t.videoMeeting.closeChat}
              </button>
              {chats.isError ? (
                <>
                  <FormMessage kind="error">{errorMessage(chats.error)}</FormMessage>
                  <button
                    className="type-link mt-3 text-action"
                    onClick={() => void chats.refetch()}
                  >
                    {t.videoMeeting.retryChat}
                  </button>
                </>
              ) : (
                <p role="status">
                  {chats.isPending ? t.common.loading : t.videoMeeting.chatUnavailable}
                </p>
              )}
            </div>
          )}
        </MeetingChatPanel>
      )}
    </div>
  );
}

function MeetingChatPanel({
  children,
  onClose,
}: {
  children: React.ReactNode;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const element = dialog.current!;
    element.showModal();
    return () => element.close();
  }, []);
  return createPortal(
    <dialog
      ref={dialog}
      className="meeting-chat-dialog"
      aria-label={t.videoMeeting.buildingChat}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div className="meeting-chat-panel-content">{children}</div>
    </dialog>,
    document.body,
  );
}

function initials(name: string) {
  return name
    .trim()
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0])
    .join('')
    .toLocaleUpperCase();
}

function avatarStyle(name: string): CSSProperties {
  return {
    '--meeting-avatar': JSON.stringify(initials(name)),
    '--meeting-camera-off': JSON.stringify(t.videoMeeting.cameraOff),
  } as CSSProperties;
}

function MeetingParticipantTile() {
  const trackRef = useTrackRefContext();
  return (
    <ParticipantTile
      style={avatarStyle(trackRef.participant.name || trackRef.participant.identity)}
    />
  );
}

function CallContent({ onLeave }: { onLeave: () => void }) {
  const tracks = useTracks([{ source: Track.Source.Camera, withPlaceholder: true }]);
  const participants = useParticipants();
  const { localParticipant } = useLocalParticipant();
  const { attributes } = useParticipantAttributes({ participant: localParticipant });
  const [error, setError] = useState(false);
  const raised = !!attributes?.['homevolve.hand'];
  async function toggleHand() {
    try {
      await localParticipant.setAttributes({
        'homevolve.hand': raised ? '' : new Date().toISOString(),
      });
      setError(false);
    } catch {
      setError(true);
    }
  }
  return (
    <>
      <div className="meeting-video-stage" data-track-count={tracks.length}>
        <GridLayout tracks={tracks}>
          <MeetingParticipantTile />
        </GridLayout>
      </div>
      <RoomAudioRenderer />
      <div className="meeting-call-controls">
        <TrackToggle source={Track.Source.Microphone}>{t.videoMeeting.microphone}</TrackToggle>
        <TrackToggle source={Track.Source.Camera}>{t.videoMeeting.camera}</TrackToggle>
        <button
          className="lk-button meeting-hand"
          aria-pressed={raised}
          onClick={() => void toggleHand()}
        >
          <Hand size={19} aria-hidden="true" />
          {raised ? t.videoMeeting.lower : t.videoMeeting.raise}
        </button>
        <button
          className="meeting-leave"
          onClick={onLeave}
          aria-label={t.videoMeeting.leave}
          title={t.videoMeeting.leave}
        >
          <LogOut size={20} aria-hidden="true" />
          <span className="meeting-mobile-copy">{t.videoMeeting.leaveShort}</span>
        </button>
      </div>
      {error && <p role="alert">{t.errors.unknown}</p>}
      <section className="meeting-participants">
        <h2 className="type-title-3">
          <Users size={19} aria-hidden="true" />
          {t.videoMeeting.participants} · {participants.length}
        </h2>
        <ul>
          {participants.map((p) => (
            <ParticipantRow key={p.identity} participant={p} />
          ))}
        </ul>
      </section>
    </>
  );
}
function ParticipantRow({ participant }: { participant: Participant }) {
  const { attributes } = useParticipantAttributes({ participant });
  const name = participant.name || participant.identity;
  return (
    <li className="meeting-participant-row">
      <span className="meeting-person-avatar" aria-hidden="true">
        {initials(name)}
      </span>
      <span className="meeting-person-name">
        {name}
        {participant.isLocal && <span className="meeting-you">{t.videoMeeting.you}</span>}
      </span>
      {attributes?.['homevolve.hand'] ? (
        <span
          className="meeting-hand-badge"
          aria-label={t.videoMeeting.handUp}
          title={t.videoMeeting.handUp}
        >
          <Hand size={17} aria-hidden="true" />
          <span>{t.videoMeeting.handUp}</span>
        </span>
      ) : (
        <Check className="meeting-person-check" size={16} aria-hidden="true" />
      )}
    </li>
  );
}
