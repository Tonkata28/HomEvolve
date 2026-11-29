"""One classification for the list, the home screen and attendance intentions."""

from datetime import datetime

from app.meetings.models import Meeting, ProtocolStatus


def is_upcoming(meeting: Meeting, now: datetime, protocol_status: ProtocolStatus | None) -> bool:
    # Preparing a draft before a meeting is not completion. A live video room remains
    # available after the scheduled start, until the organizer ends it.
    if meeting.cancelled_at or meeting.room_ended_at or protocol_status == ProtocolStatus.PUBLISHED:
        return False
    return meeting.starts_at > now or meeting.internal_video
