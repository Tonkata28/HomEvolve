"""General meetings and the protocol assistant (MEET01–MEET09).

The manager plans a meeting with its agenda; residents see it and may say whether they will come.
After the meeting the manager answers the assistant's questions (who chaired, who took the minutes,
how many attended, were there proxies, and for each agenda item: discussed? proposal? voted? result?).
The protocol is generated from those answers only. A draft is never shown to residents as decisions;
only a published protocol is (MEET09).
"""

import uuid
from collections.abc import Collection
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings import access
from app.buildings.models import Building, Condominium
from app.chat import service as chat
from app.db import utcnow
from app.errors import ApiError, ErrorCode
from app.finance.charges import units_of
from app.meetings import ai_editor, documents, quorum
from app.meetings.lifecycle import is_upcoming
from app.meetings.models import (
    AgendaItem,
    AttendanceIntention,
    Meeting,
    MeetingKind,
    Protocol,
    ProtocolStatus,
)
from app.meetings.schemas import (
    AgendaItemOut,
    AiSuggestionsOut,
    DecisionOut,
    MeetingIn,
    MeetingOut,
    MeetingUnitOut,
    ProtocolIn,
    ProtocolInfoOut,
    ProtocolOut,
)
from app.notifications import service as notifications
from app.notifications.service import Kind
from app.realtime import hub


def meetings(db: DbSession, user: User, building_id: uuid.UUID) -> list[MeetingOut]:
    """Meetings of my condominiums in this building: upcoming first, then the history, newest first."""
    if not access.in_building(db, user, building_id):
        raise _not_found()
    condominiums = db.scalars(select(Condominium.id).where(Condominium.building_id == building_id)).all()
    mine = [c for c in condominiums if access.is_member(db, user, c)]
    rows = db.scalars(select(Meeting).where(Meeting.condominium_id.in_(mine))).all()
    now = utcnow()
    statuses = dict(
        db.execute(
            select(Protocol.meeting_id, Protocol.status).where(Protocol.meeting_id.in_([m.id for m in rows]))
        ).all()
    )
    upcoming = sorted((m for m in rows if is_upcoming(m, now, statuses.get(m.id))), key=lambda m: m.starts_at)
    history = sorted(
        (m for m in rows if not is_upcoming(m, now, statuses.get(m.id))),
        key=lambda m: m.starts_at,
        reverse=True,
    )
    return [_out(db, user, m) for m in [*upcoming, *history]]


def upcoming(db: DbSession, condominium_ids: Collection[uuid.UUID]) -> list[Meeting]:
    """Only the meetings still to come, soonest first („Актуално“): two queries, however many there are."""
    rows = db.execute(
        select(Meeting, Protocol.status)
        .outerjoin(Protocol, Protocol.meeting_id == Meeting.id)
        .where(
            Meeting.condominium_id.in_(condominium_ids),
            Meeting.cancelled_at.is_(None),
            Meeting.room_ended_at.is_(None),
        )
        .order_by(Meeting.starts_at)
    ).all()
    now = utcnow()
    return [meeting for meeting, status in rows if is_upcoming(meeting, now, status)]


def plan(db: DbSession, user: User, building_id: uuid.UUID, data: MeetingIn) -> MeetingOut:
    # The manager or the controller convenes the general meeting (ЗУЕС чл. 12, ал. 1).
    condominium = _managed_condominium(db, user, building_id, data.condominium_id, controller_too=True)
    starts_at = data.starts_at.astimezone(UTC).replace(tzinfo=None)
    if starts_at <= utcnow():
        raise ApiError(
            400, ErrorCode.VALIDATION_FAILED, "In the past", {"startsAt": "Събранието трябва да е в бъдещето"}
        )
    meeting = Meeting(
        condominium_id=condominium.id,
        building_id=building_id,
        kind=data.kind,
        starts_at=starts_at,
        place=data.place.strip(),
        format=data.format,
        online_url=data.online_url,
        internal_video=data.internal_video,
        chair=(data.chair or "").strip() or None,
        secretary=(data.secretary or "").strip() or None,
        created_by_id=user.id,
        created_by_name=user.full_name,
    )
    db.add(meeting)
    db.flush()
    db.add_all([AgendaItem(meeting_id=meeting.id, position=i, title=t) for i, t in enumerate(data.agenda)])
    _notify(db, user, meeting, Kind.MEETING)
    db.commit()
    # Everyone hears about it in the building chat, as an announcement from the management (NOT02).
    when = documents.local(meeting.starts_at)
    chat.announce(
        db,
        user,
        building_id,
        f"Насрочено е {documents.KIND_TITLES[meeting.kind]}: "
        f"{documents.long_date(meeting.starts_at)} от {when:%H:%M} ч., "
        f"{meeting.place}. Дневният ред е в „Общност → Събрания“.",
    )
    _nudge(db, building_id)
    return _out(db, user, meeting)


def intend(db: DbSession, user: User, meeting_id: uuid.UUID, going: bool) -> MeetingOut:
    """„Ще присъствам“ helps plan the quorum; it is not the official attendance (that is in the protocol)."""
    meeting = _meeting(db, user, meeting_id)
    record = _protocol(db, meeting.id)
    if meeting.starts_at <= utcnow() or not is_upcoming(meeting, utcnow(), record.status if record else None):
        raise ApiError(409, ErrorCode.VALIDATION_FAILED, "Past", {"_": "Събранието вече е минало"})
    row = db.scalar(
        select(AttendanceIntention).where(
            AttendanceIntention.meeting_id == meeting.id, AttendanceIntention.user_id == user.id
        )
    )
    if row is None:
        db.add(AttendanceIntention(meeting_id=meeting.id, user_id=user.id, going=going))
    else:
        row.going = going
    db.commit()
    return _out(db, user, meeting)


def cancel(db: DbSession, user: User, meeting_id: uuid.UUID) -> MeetingOut:
    meeting = _managed(db, user, meeting_id)
    db.refresh(meeting, with_for_update=True)
    record = _protocol(db, meeting.id)
    if record and record.status == ProtocolStatus.PUBLISHED:
        raise ApiError(
            409,
            ErrorCode.VALIDATION_FAILED,
            "Published",
            {"_": "Събрание с публикуван протокол не се отменя"},
        )
    if meeting.cancelled_at is None:
        meeting.cancelled_at = utcnow()
        _notify(db, user, meeting, Kind.MEETING_CANCELLED)
        db.commit()
        _nudge(db, meeting.building_id)
    return _out(db, user, meeting)


def protocol(db: DbSession, user: User, meeting_id: uuid.UUID) -> ProtocolOut:
    """The manager sees the draft and its answers; others only a published protocol."""
    meeting = _meeting(db, user, meeting_id)
    record = _protocol(db, meeting.id)
    manager = access.is_manager(db, user, meeting.condominium_id)
    if not manager and (record is None or record.status != ProtocolStatus.PUBLISHED):
        raise _not_found()
    return ProtocolOut(
        meeting=_out(db, user, meeting),
        info=_info(record) if record else None,
        answers=ProtocolIn.model_validate(record.answers) if record else None,
        total_units=len(units_of(db, meeting.condominium_id)),
        units=[
            MeetingUnitOut(
                id=u.id,
                number=u.number,
                entrance=u.entrance.name,
                ideal_parts=float(u.ideal_parts) if u.ideal_parts is not None else None,
            )
            for u in units_of(db, meeting.condominium_id)
        ]
        if manager
        else [],
        dominant_owner=quorum.dominant_owner(db, meeting.condominium_id) if manager else False,
    )


def save_protocol(db: DbSession, user: User, meeting_id: uuid.UUID, data: ProtocolIn) -> ProtocolOut:
    meeting = _managed(db, user, meeting_id)
    db.refresh(meeting, with_for_update=True)
    if meeting.cancelled_at:
        raise ApiError(409, ErrorCode.VALIDATION_FAILED, "Cancelled", {"_": "Събранието е отменено"})
    agenda = {str(item.id) for item in meeting.agenda}
    given = [str(item.agenda_item_id) for item in data.items]
    if sorted(given) != sorted(agenda):
        raise ApiError(
            400, ErrorCode.VALIDATION_FAILED, "Agenda", {"items": "Отговори за всяка точка от дневния ред"}
        )
    if meeting.kind == MeetingKind.DISCUSSION and any(item.voted for item in data.items):
        # MEET07: an informal discussion is never presented as a general meeting with votes.
        raise ApiError(400, ErrorCode.VALIDATION_FAILED, "No votes", {"items": "При обсъждане не се гласува"})
    record = _protocol(db, meeting.id)
    answers = data.model_dump(mode="json")
    if record is None:
        record = Protocol(
            meeting_id=meeting.id,
            status=ProtocolStatus.DRAFT,
            version=1,
            answers=answers,
            author_id=user.id,
            author_name=user.full_name,
            updated_at=utcnow(),
        )
        db.add(record)
    else:
        if record.status == ProtocolStatus.PUBLISHED:
            raise ApiError(
                409, ErrorCode.VALIDATION_FAILED, "Published", {"_": "Публикуваният протокол не се променя"}
            )
        record.answers = answers
        record.version += 1
        record.author_id = user.id
        record.author_name = user.full_name
        record.updated_at = utcnow()
    db.commit()
    _nudge(db, meeting.building_id)
    return protocol(db, user, meeting.id)


def ai_suggestions(db: DbSession, user: User, meeting_id: uuid.UUID, data: ProtocolIn) -> AiSuggestionsOut:
    meeting = _managed(db, user, meeting_id)
    return ai_editor.suggest(db, user, meeting, data)


def publish(db: DbSession, user: User, meeting_id: uuid.UUID) -> ProtocolOut:
    meeting = _managed(db, user, meeting_id)
    db.refresh(meeting, with_for_update=True)
    record = _protocol(db, meeting.id)
    if meeting.cancelled_at:
        raise ApiError(409, ErrorCode.VALIDATION_FAILED, "Cancelled", {"_": "Събранието е отменено"})
    if record is None:
        raise ApiError(409, ErrorCode.VALIDATION_FAILED, "No draft", {"_": "Първо попълни протокола"})
    if meeting.starts_at > utcnow():
        raise ApiError(
            409, ErrorCode.VALIDATION_FAILED, "Not yet", {"_": "Протоколът се публикува след събранието"}
        )
    if meeting.internal_video and not meeting.room_ended_at:
        raise ApiError(
            409,
            ErrorCode.VALIDATION_FAILED,
            "Room still open",
            {"_": "Първо приключи видеосрещата за всички участници"},
        )
    if record.status != ProtocolStatus.PUBLISHED:
        record.status = ProtocolStatus.PUBLISHED
        record.published_at = utcnow()
        _notify(db, user, meeting, Kind.PROTOCOL)
        db.commit()
        _nudge(db, meeting.building_id)
    return protocol(db, user, meeting.id)


def protocol_file(db: DbSession, user: User, meeting_id: uuid.UUID, kind: str) -> tuple[bytes, str, str]:
    """(content, media type, file name). Residents get only a published protocol."""
    out = protocol(db, user, meeting_id)  # checks the rights
    meeting = db.get(Meeting, meeting_id)
    record = _protocol(db, meeting.id)
    if record is None:
        raise _not_found()
    lines = documents.protocol_lines(
        meeting,
        record,
        _building_label(db, meeting),
        out.total_units,
        {
            str(u.id): (f"Ап. {u.number} · Вход {u.entrance.name}", float(u.ideal_parts or 0))
            for u in units_of(db, meeting.condominium_id)
        },
        quorum.dominant_owner(db, meeting.condominium_id),
    )
    name = f"protokol-{documents.local(meeting.starts_at):%Y-%m-%d}"
    if kind == "docx":
        return (
            documents.to_docx(lines),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            f"{name}.docx",
        )
    return documents.to_pdf(lines, "Протокол"), "application/pdf", f"{name}.pdf"


def invitation_file(db: DbSession, user: User, meeting_id: uuid.UUID) -> tuple[bytes, str, str]:
    meeting = _meeting(db, user, meeting_id)
    lines = documents.invitation_lines(meeting, _building_label(db, meeting), meeting.created_by_name)
    name = f"pokana-{documents.local(meeting.starts_at):%Y-%m-%d}.pdf"
    return documents.to_pdf(lines, "Покана"), "application/pdf", name


def _out(db: DbSession, user: User, meeting: Meeting) -> MeetingOut:
    now = utcnow()
    record = _protocol(db, meeting.id)
    counts = dict(
        db.execute(
            select(AttendanceIntention.going, func.count())
            .where(AttendanceIntention.meeting_id == meeting.id)
            .group_by(AttendanceIntention.going)
        ).all()
    )
    mine = db.scalar(
        select(AttendanceIntention.going).where(
            AttendanceIntention.meeting_id == meeting.id, AttendanceIntention.user_id == user.id
        )
    )
    decisions = []
    if record and record.status == ProtocolStatus.PUBLISHED:
        titles = {str(item.id): item.title for item in meeting.agenda}
        for item in record.answers["items"]:
            if item["discussed"]:
                decisions.append(
                    DecisionOut(
                        title=titles.get(item["agenda_item_id"], ""),
                        result=item["result"],
                        text=item.get("proposal") or item.get("summary"),
                        follow_up=item.get("follow_up"),
                    )
                )
    manager = access.is_manager(db, user, meeting.condominium_id)
    upcoming = is_upcoming(meeting, now, record.status if record else None)
    return MeetingOut(
        id=meeting.id,
        condominium_id=meeting.condominium_id,
        kind=meeting.kind,
        starts_at=_utc(meeting.starts_at),
        place=meeting.place,
        format=meeting.format,
        online_url=meeting.online_url,
        internal_video=meeting.internal_video,
        room_ended_at=_utc(meeting.room_ended_at) if meeting.room_ended_at else None,
        chair=meeting.chair,
        secretary=meeting.secretary,
        agenda=[AgendaItemOut(id=item.id, title=item.title) for item in meeting.agenda],
        cancelled=meeting.cancelled_at is not None,
        past=meeting.starts_at <= now,
        upcoming=upcoming,
        my_intention=mine,
        going=counts.get(True, 0),
        not_going=counts.get(False, 0),
        protocol=_info(record) if record and (manager or record.status == ProtocolStatus.PUBLISHED) else None,
        decisions=decisions,
        can_manage=manager,
        can_intend=upcoming and meeting.starts_at > now,
    )


def _info(record: Protocol) -> ProtocolInfoOut:
    return ProtocolInfoOut(
        status=record.status,
        version=record.version,
        author_name=record.author_name,
        updated_at=_utc(record.updated_at),
        published_at=_utc(record.published_at) if record.published_at else None,
    )


def _building_label(db: DbSession, meeting: Meeting) -> str:
    building = db.get(Building, meeting.building_id)
    condominium = db.get(Condominium, meeting.condominium_id)
    entrances = ", ".join(e.name for e in condominium.entrances)
    together = building.management_mode == "TOGETHER"
    where = "" if together else f", вход {entrances}"
    return f"{building.name}, {building.address}{where}, {building.city}"


def _protocol(db: DbSession, meeting_id: uuid.UUID) -> Protocol | None:
    return db.scalar(select(Protocol).where(Protocol.meeting_id == meeting_id))


def _meeting(db: DbSession, user: User, meeting_id: uuid.UUID) -> Meeting:
    meeting = db.get(Meeting, meeting_id)
    if (
        meeting is None
        or not access.in_building(db, user, meeting.building_id)
        or not access.is_member(db, user, meeting.condominium_id)
    ):
        raise _not_found()
    return meeting


def _managed(db: DbSession, user: User, meeting_id: uuid.UUID) -> Meeting:
    meeting = _meeting(db, user, meeting_id)
    if not access.is_manager(db, user, meeting.condominium_id):
        raise _not_found()
    return meeting


def _managed_condominium(
    db: DbSession,
    user: User,
    building_id: uuid.UUID,
    condominium_id: uuid.UUID | None,
    controller_too: bool = False,
) -> Condominium:
    condominiums = db.scalars(
        select(Condominium).where(Condominium.building_id == building_id).order_by(Condominium.created_at)
    ).all()
    for condominium in condominiums:
        if (condominium_id is None or condominium.id == condominium_id) and (
            access.is_manager(db, user, condominium.id)
            or (controller_too and access.is_controller(db, user, condominium.id))
        ):
            return condominium
    raise _not_found()


def _nudge(db: DbSession, building_id: uuid.UUID) -> None:
    hub.publish(
        access.building_user_ids(db, building_id), {"type": "community", "buildingId": str(building_id)}
    )


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC)


def _not_found() -> ApiError:
    return ApiError(404, ErrorCode.NOT_FOUND, "Not found")


def _notify(db: DbSession, user: User, meeting: Meeting, kind: Kind) -> None:
    notifications.notify(
        db,
        notifications.condominium_user_ids(db, meeting.condominium_id),
        meeting.building_id,
        kind,
        {
            "meetingId": str(meeting.id),
            "kind": meeting.kind.value,
            "startsAt": meeting.starts_at.isoformat(),
            "place": meeting.place,
        },
        skip=user.id,
    )
