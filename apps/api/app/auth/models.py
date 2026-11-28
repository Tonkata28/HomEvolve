"""Tables of the auth module: users, sessions (signed-in devices) and e-mailed tokens."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, Enum, ForeignKey, Index, String, func
from sqlalchemy.dialects.postgresql import TIMESTAMP, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, utcnow

# Times are stored as UTC without a time zone, millisecond precision.
Timestamp = TIMESTAMP(precision=3)


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String, unique=True)
    full_name: Mapped[str] = mapped_column(String)
    password_hash: Mapped[str] = mapped_column(String)
    email_verified_at: Mapped[datetime | None] = mapped_column(Timestamp)
    phone: Mapped[str | None] = mapped_column(String)  # contact for neighbours, not used to sign in
    # Profile photo (app/images). Plain id, no foreign key object: images live in their own module.
    photo_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    # App and e-mail language: "bg" or "en". Chosen in the profile (or at registration).
    language: Mapped[str] = mapped_column(String(2), default="bg", server_default="bg")
    # CONTACTS01: what neighbours in my buildings may see. Private until switched on.
    share_entrance: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    share_unit: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    share_phone: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    share_email: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    password_changed_at: Mapped[datetime | None] = mapped_column(Timestamp)
    terms_accepted_at: Mapped[datetime] = mapped_column(Timestamp)
    created_at: Mapped[datetime] = mapped_column(
        Timestamp, default=utcnow, server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(Timestamp, default=utcnow, onupdate=utcnow)

    # Deleting a user deletes their sessions and tokens too (ON DELETE CASCADE in the database).
    sessions: Mapped[list["Session"]] = relationship(back_populates="user", passive_deletes=True)


class Session(Base):
    """One signed-in device. Revoking the row signs that device out immediately."""

    __tablename__ = "sessions"
    __table_args__ = (Index("sessions_user_id_idx", "user_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE", onupdate="CASCADE")
    )
    # SHA-256 of the current refresh token secret; the token itself is never stored.
    refresh_token_hash: Mapped[str] = mapped_column(String)
    user_agent: Mapped[str | None] = mapped_column(String)
    expires_at: Mapped[datetime] = mapped_column(Timestamp)
    revoked_at: Mapped[datetime | None] = mapped_column(Timestamp)
    created_at: Mapped[datetime] = mapped_column(
        Timestamp, default=utcnow, server_default=func.current_timestamp()
    )
    last_used_at: Mapped[datetime] = mapped_column(
        Timestamp, default=utcnow, server_default=func.current_timestamp()
    )

    user: Mapped[User] = relationship(back_populates="sessions")


class EmailTokenType(enum.StrEnum):
    # Link in the "confirm your e-mail" message.
    VERIFY_EMAIL = "VERIFY_EMAIL"
    # Lets the device that registered sign in automatically once the e-mail is confirmed.
    REGISTRATION_WAIT = "REGISTRATION_WAIT"
    # Six-digit code for a forgotten password.
    RESET_PASSWORD = "RESET_PASSWORD"


class EmailToken(Base):
    """Short-lived, single-use secrets sent by e-mail (or held by the registering device)."""

    __tablename__ = "email_tokens"
    __table_args__ = (
        Index("email_tokens_user_id_type_idx", "user_id", "type"),
        Index("email_tokens_token_hash_idx", "token_hash"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE", onupdate="CASCADE")
    )
    type: Mapped[EmailTokenType] = mapped_column(Enum(EmailTokenType, name="EmailTokenType"))
    token_hash: Mapped[str] = mapped_column(String)
    expires_at: Mapped[datetime] = mapped_column(Timestamp)
    used_at: Mapped[datetime | None] = mapped_column(Timestamp)
    # Wrong guesses so far; the token is dead after too many.
    attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        Timestamp, default=utcnow, server_default=func.current_timestamp()
    )

    user: Mapped[User] = relationship()
