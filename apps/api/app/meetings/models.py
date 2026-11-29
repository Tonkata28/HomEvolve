"""General meetings and the protocol assistant (MEET01–MEET09).

meeting    ── a general meeting, an extraordinary one, or an informal discussion; date, place,
              format, agenda
intention  ── "Ще присъствам / Няма да присъствам": helps estimate the quorum, not official attendance
protocol   ── the manager's answers to the assistant's questions (MEET03), kept as structured data;
              the DOCX and PDF are generated from it, never typed freely, so nothing is invented
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, Enum, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import Timestamp
from app.buildings.models import _created_at, _uuid_pk
from app.db import Base


class MeetingKind(enum.StrEnum):
    GENERAL = "GENERAL"  # „Общо събрание“
    EXTRAORDINARY = "EXTRAORDINARY"  # „Извънредно общо събрание“
    DISCUSSION = "DISCUSSION"  # „Обсъждане“: not a general meeting, never makes decisions (MEET07)


class MeetingFormat(enum.StrEnum):
    IN_PERSON = "IN_PERSON"
    ONLINE = "ONLINE"
    HYBRID = "HYBRID"


class ProtocolStatus(enum.StrEnum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"


def _user() -> Mapped:
    return mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))


class Meeting(Base):
    __tablename__ = "meetings"

    id: Mapped[uuid.UUID] = _uuid_pk()
    condominium_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("condominiums.id", ondelete="CASCADE"), index=True
    )
    building_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("buildings.id", ondelete="CASCADE")
    )
    kind: Mapped[MeetingKind] = mapped_column(Enum(MeetingKind, name="MeetingKind"))
    starts_at: Mapped[datetime] = mapped_column(Timestamp)  # UTC
    place: Mapped[str] = mapped_column(String)
    format: Mapped[MeetingFormat] = mapped_column(Enum(MeetingFormat, name="MeetingFormat"))
    online_url: Mapped[str | None] = mapped_column(String)
    internal_video: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    room_started_at: Mapped[datetime | None] = mapped_column(Timestamp)
    room_ended_at: Mapped[datetime | None] = mapped_column(Timestamp)
    chair: Mapped[str | None] = mapped_column(String)  # planned; confirmed in the protocol
    secretary: Mapped[str | None] = mapped_column(String)
    created_by_id: Mapped[uuid.UUID | None] = _user()
    created_by_name: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = _created_at()
    cancelled_at: Mapped[datetime | None] = mapped_column(Timestamp)

    agenda: Mapped[list["AgendaItem"]] = relationship(order_by="AgendaItem.position")


class AgendaItem(Base):
    __tablename__ = "agenda_items"

    id: Mapped[uuid.UUID] = _uuid_pk()
    meeting_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("meetings.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String)


class AttendanceIntention(Base):
    __tablename__ = "attendance_intentions"
    __table_args__ = (UniqueConstraint("meeting_id", "user_id"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    meeting_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("meetings.id", ondelete="CASCADE")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    going: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = _created_at()


class Protocol(Base):
    """The assistant's answers. `answers` holds one entry per agenda item (see schemas.ProtocolIn)."""

    __tablename__ = "protocols"

    id: Mapped[uuid.UUID] = _uuid_pk()
    meeting_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("meetings.id", ondelete="CASCADE"), unique=True
    )
    status: Mapped[ProtocolStatus] = mapped_column(Enum(ProtocolStatus, name="ProtocolStatus"))
    version: Mapped[int] = mapped_column(Integer)  # +1 on every save (MEET05)
    answers: Mapped[dict] = mapped_column(JSONB)
    author_id: Mapped[uuid.UUID | None] = _user()
    author_name: Mapped[str] = mapped_column(String)
    updated_at: Mapped[datetime] = _created_at()
    published_at: Mapped[datetime | None] = mapped_column(Timestamp)
