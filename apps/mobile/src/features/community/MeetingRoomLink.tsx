import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router';
import { locale, t } from '../../strings';
import { fetchMeetingRoom, roomKey } from './meetings-api';

export function roomDate(iso: string) {
  return new Date(iso).toLocaleString(locale, {
    timeZone: 'Europe/Sofia',
    day: 'numeric',
    month: 'long',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function MeetingRoomLink({
  meetingId,
  buildingId,
}: {
  meetingId: string;
  buildingId: string;
}) {
  const query = useQuery({
    queryKey: roomKey(meetingId),
    queryFn: () => fetchMeetingRoom(meetingId),
    refetchInterval: 10_000,
  });
  const room = query.data;
  return (
    <div className="mt-4 rounded-xl bg-action-soft p-3">
      <p className="type-body-strong text-action">{t.videoMeeting.integrated}</p>
      {room?.canJoin ? (
        <Link
          className="type-body-strong mt-2 flex min-h-11 items-center justify-center rounded-pill bg-action px-4 text-action-text"
          to={`/buildings/${buildingId}/community/meetings/${meetingId}/room`}
        >
          {t.videoMeeting.join}
        </Link>
      ) : (
        <button
          disabled
          className="type-caption-strong mt-2 min-h-11 w-full rounded-pill bg-surface px-3 text-text-muted"
        >
          {!room
            ? query.isError
              ? t.videoMeeting.connectionLost
              : t.common.loading
            : room.state === 'CANCELLED'
              ? t.videoMeeting.cancelled
              : room.state === 'ENDED'
                ? t.videoMeeting.ended
                : room.state === 'SCHEDULED'
                  ? t.videoMeeting.availableAt(roomDate(room.opensAt))
                  : t.videoMeeting.notConfigured}
        </button>
      )}
      {room?.canJoin && room.state === 'WAITING' && (
        <p className="type-caption mt-2 text-text-muted">
          {t.videoMeeting.startsAt(roomDate(room.startsAt))}
        </p>
      )}
    </div>
  );
}
