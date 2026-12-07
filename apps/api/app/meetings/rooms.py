"""Room admission stays in HomEvolve; media is carried by LiveKit, never our API worker."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from livekit import api as video
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import User
from app.auth.schemas import CamelModel
from app.buildings import access
from app.config import get_settings
from app.db import utcnow
from app.errors import ApiError, ErrorCode
from app.meetings.models import Meeting, Protocol, ProtocolStatus
from app.notifications import service as notifications
from app.realtime import hub


class RoomOut(CamelModel):
    meeting_id: uuid.UUID
    building_id: uuid.UUID
    starts_at: datetime
    opens_at: datetime
    server_now: datetime
    started_at: datetime | None
    ended_at: datetime | None
    state: Literal["SCHEDULED", "WAITING", "LIVE", "ENDED", "CANCELLED"]
    configured: bool
    can_host: bool
    can_join: bool
    agenda: list[str]


class JoinOut(CamelModel):
    url: str
    token: str


def configured() -> bool:
    s = get_settings()
    return bool(
        s.livekit_url and s.livekit_api_key.get_secret_value() and s.livekit_api_secret.get_secret_value()
    )


def _meeting(db: Session, user: User, meeting_id: uuid.UUID, *, lock: bool = False) -> Meeting:
    query = select(Meeting).where(Meeting.id == meeting_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    m = db.scalar(query)
    if (
        m is None
        or not access.in_building(db, user, m.building_id)
        or not access.is_member(db, user, m.condominium_id)
    ):
        raise ApiError(404, ErrorCode.NOT_FOUND, "Not found")
    if not m.internal_video:
        raise ApiError(404, ErrorCode.NOT_FOUND, "No integrated room")
    return m


def _host(db: Session, user: User, m: Meeting) -> bool:
    return access.is_manager(db, user, m.condominium_id) or (
        m.created_by_id == user.id and access.is_controller(db, user, m.condominium_id)
    )


def _out(db: Session, user: User, m: Meeting) -> RoomOut:
    now = utcnow()
    opens = m.starts_at - timedelta(hours=1)
    published = (
        db.scalar(
            select(Protocol.id).where(
                Protocol.meeting_id == m.id, Protocol.status == ProtocolStatus.PUBLISHED
            )
        )
        is not None
    )
    state = (
        "CANCELLED"
        if m.cancelled_at
        else "ENDED"
        if m.room_ended_at or published
        else "SCHEDULED"
        if now < opens
        else "LIVE"
        if m.room_started_at
        else "WAITING"
    )
    return RoomOut(
        meeting_id=m.id,
        building_id=m.building_id,
        starts_at=m.starts_at.replace(tzinfo=UTC),
        opens_at=opens.replace(tzinfo=UTC),
        server_now=now.replace(tzinfo=UTC),
        started_at=m.room_started_at.replace(tzinfo=UTC) if m.room_started_at else None,
        ended_at=m.room_ended_at.replace(tzinfo=UTC) if m.room_ended_at else None,
        state=state,
        configured=configured(),
        can_host=_host(db, user, m),
        can_join=configured() and state in {"WAITING", "LIVE"},
        agenda=[a.title for a in m.agenda],
    )


def status(db: Session, user: User, meeting_id: uuid.UUID) -> RoomOut:
    return _out(db, user, _meeting(db, user, meeting_id))


def _admit(db: Session, user: User, m: Meeting) -> RoomOut:
    info = _out(db, user, m)
    if info.state not in {"WAITING", "LIVE"}:
        raise ApiError(409, ErrorCode.VALIDATION_FAILED, "Room is not open")
    if not info.configured:
        raise ApiError(503, ErrorCode.INTERNAL, "Video meetings are not configured")
    return info


def _client() -> video.LiveKitAPI:
    s = get_settings()
    return video.LiveKitAPI(
        s.livekit_url, s.livekit_api_key.get_secret_value(), s.livekit_api_secret.get_secret_value()
    )


def room_name(m: Meeting) -> str:
    return f"homevolve-meeting-{m.id}"


async def ensure_room(m: Meeting) -> None:
    async with _client() as client:
        await client.room.create_room(
            video.CreateRoomRequest(name=room_name(m), empty_timeout=300, max_participants=100)
        )


async def close_room(m: Meeting) -> None:
    if not configured():
        return
    async with _client() as client:
        try:
            await client.room.delete_room(video.DeleteRoomRequest(room=room_name(m)))
        except video.TwirpError as error:
            if error.code != "not_found":
                raise


async def join(db: Session, user: User, meeting_id: uuid.UUID) -> JoinOut:
    m = _meeting(db, user, meeting_id, lock=True)
    _admit(db, user, m)
    try:
        await ensure_room(m)
    except Exception:
        db.rollback()
        raise ApiError(503, ErrorCode.INTERNAL, "Video service is unavailable") from None
    s = get_settings()
    token = (
        video.AccessToken(s.livekit_api_key.get_secret_value(), s.livekit_api_secret.get_secret_value())
        .with_identity(str(user.id))
        .with_name(user.full_name)
        .with_ttl(timedelta(seconds=60))
        .with_grants(
            video.VideoGrants(
                room_join=True,
                room=room_name(m),
                room_admin=False,
                can_publish=True,
                can_subscribe=True,
                can_publish_data=False,
                can_update_own_metadata=True,
                can_publish_sources=["camera", "microphone"],
            )
        )
        .to_jwt()
    )
    db.commit()  # release the room lock; join/end/cancel are serialized
    return JoinOut(url=s.livekit_url, token=token)


def start(db: Session, user: User, meeting_id: uuid.UUID) -> RoomOut:
    m = _meeting(db, user, meeting_id, lock=True)
    if not _host(db, user, m):
        raise ApiError(403, ErrorCode.FORBIDDEN, "Only the organizer starts the meeting")
    _admit(db, user, m)
    if utcnow() < m.starts_at:
        raise ApiError(409, ErrorCode.VALIDATION_FAILED, "The scheduled start time has not arrived")
    if m.room_started_at is None:
        m.room_started_at = utcnow()
        notifications.notify(
            db,
            notifications.condominium_user_ids(db, m.condominium_id),
            m.building_id,
            notifications.Kind.MEETING_STARTED,
            {"meetingId": str(m.id), "kind": m.kind.value, "startsAt": m.starts_at.isoformat()},
            skip=user.id,
        )
    db.commit()
    _nudge(db, m)
    return _out(db, user, m)


async def end(db: Session, user: User, meeting_id: uuid.UUID) -> RoomOut:
    m = _meeting(db, user, meeting_id, lock=True)
    if not _host(db, user, m):
        raise ApiError(403, ErrorCode.FORBIDDEN, "Only the organizer ends the meeting")
    if m.room_ended_at is None:
        m.room_ended_at = utcnow()
    db.commit()  # deny new admissions even if the external service is temporarily unavailable
    _nudge(db, m)
    try:
        await close_room(m)
    except Exception:
        raise ApiError(
            503, ErrorCode.INTERNAL, "Room closed for new entries; retry ending the video call"
        ) from None
    return _out(db, user, m)


def _nudge(db: Session, m: Meeting) -> None:
    hub.publish(
        access.building_user_ids(db, m.building_id), {"type": "community", "buildingId": str(m.building_id)}
    )
