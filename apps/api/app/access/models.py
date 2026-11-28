"""Tables of the access module: the controller on each entrance and every unlock request."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import Enum, ForeignKey, Index, Integer, String, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import Timestamp
from app.buildings.models import Entrance
from app.db import Base, utcnow


class UnlockStatus(enum.StrEnum):
    DENIED = "DENIED"  # the person has no right to this entrance; kept for the record
    SENT = "SENT"  # the command went to the controller; waiting for its answer
    EXECUTED = "EXECUTED"  # the controller confirmed it ran the command (not "the door is open")
    FAILED = "FAILED"  # no controller, controller offline, or it reported an error
    EXPIRED = "EXPIRED"  # no answer before the command expired


class UnlockReason(enum.StrEnum):
    """Why a request did not end in EXECUTED. The app shows a matching sentence."""

    NOT_ALLOWED = "NOT_ALLOWED"
    NO_DEVICE = "NO_DEVICE"
    DEVICE_OFFLINE = "DEVICE_OFFLINE"
    DEVICE_ERROR = "DEVICE_ERROR"
    NO_ANSWER = "NO_ANSWER"


class AccessDevice(Base):
    """An ESP32 controller fixed to one entrance (SEC03). How it signs in is up to device_link.py."""

    __tablename__ = "access_devices"
    __table_args__ = (
        # One working controller per entrance; a replaced one stays in history with revoked_at.
        Index(
            "access_devices_one_per_entrance_idx",
            "entrance_id",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    entrance_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("entrances.id", ondelete="CASCADE")
    )
    name: Mapped[str] = mapped_column(String)  # shown in the app, e.g. "Главен вход"
    created_at: Mapped[datetime] = mapped_column(
        Timestamp, default=utcnow, server_default=func.current_timestamp()
    )
    revoked_at: Mapped[datetime | None] = mapped_column(Timestamp)

    key_version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    # Optional extra restriction for a demonstration controller. Normal entrance rights still apply.
    # RESTRICT prevents deleting the account from silently making the controller unrestricted.
    allowed_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )

    entrance: Mapped[Entrance] = relationship()


class UnlockRequest(Base):
    """One press of the button. Never deleted: it is the record of who opened which entrance and when."""

    __tablename__ = "unlock_requests"
    __table_args__ = (
        # The app sends a fresh clientId with every press; a repeated request returns the first
        # result instead of sending the command again (AT11).
        UniqueConstraint("user_id", "client_id", name="unlock_requests_once_per_client_id"),
        Index("unlock_requests_entrance_created_idx", "entrance_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    client_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    entrance_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("entrances.id", ondelete="CASCADE")
    )
    device_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("access_devices.id", ondelete="SET NULL")
    )
    status: Mapped[UnlockStatus] = mapped_column(Enum(UnlockStatus, name="UnlockStatus"))
    reason: Mapped[UnlockReason | None] = mapped_column(Enum(UnlockReason, name="UnlockReason"))
    created_at: Mapped[datetime] = mapped_column(
        Timestamp, default=utcnow, server_default=func.current_timestamp()
    )
    # The controller must refuse the command after this moment (set when it is sent).
    expires_at: Mapped[datetime | None] = mapped_column(Timestamp)
    finished_at: Mapped[datetime | None] = mapped_column(Timestamp)
