"""Signals (ISSUE01–ISSUE04) and polls of a building.

issue         ── "something is broken": title, description, photo, where, status
issue event   ── its history: created, status changes, updates, withdrawal requests and decisions
confirmation  ── another resident says "same for me"
withdrawal    ── the author asks to withdraw it; the manager approves or rejects
poll          ── a question with options and a deadline; one vote per apartment
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import Enum, ForeignKey, Index, Integer, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import Timestamp
from app.buildings.models import _created_at, _uuid_pk
from app.db import Base


class IssueStatus(enum.StrEnum):
    NEW = "NEW"
    IN_PROGRESS = "IN_PROGRESS"
    RESOLVED = "RESOLVED"
    WITHDRAWN = "WITHDRAWN"


class IssueEventKind(enum.StrEnum):
    CREATED = "CREATED"
    STATUS = "STATUS"
    NOTE = "NOTE"
    WITHDRAWAL_REQUESTED = "WITHDRAWAL_REQUESTED"
    WITHDRAWAL_APPROVED = "WITHDRAWAL_APPROVED"
    WITHDRAWAL_REJECTED = "WITHDRAWAL_REJECTED"


class WithdrawalStatus(enum.StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


def _user(nullable: bool = True) -> Mapped:
    return mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=nullable)


class Issue(Base):
    __tablename__ = "issues"
    __table_args__ = (Index("issues_building_idx", "building_id", "status"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    building_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("buildings.id", ondelete="CASCADE")
    )
    # Where: an entrance (its manager handles it) and maybe a floor. Without one, any manager.
    entrance_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("entrances.id", ondelete="SET NULL")
    )
    floor: Mapped[int | None] = mapped_column(Integer)
    author_id: Mapped[uuid.UUID | None] = _user()
    author_name: Mapped[str] = mapped_column(String)
    title: Mapped[str] = mapped_column(String)
    description: Mapped[str] = mapped_column(String)
    photo_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("chat_attachments.id", ondelete="SET NULL")
    )
    status: Mapped[IssueStatus] = mapped_column(Enum(IssueStatus, name="IssueStatus"))
    last_update: Mapped[str | None] = mapped_column(String)  # the manager's latest note
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _created_at()
    closed_at: Mapped[datetime | None] = mapped_column(Timestamp)


class IssueEvent(Base):
    __tablename__ = "issue_events"

    id: Mapped[uuid.UUID] = _uuid_pk()
    issue_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("issues.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[IssueEventKind] = mapped_column(Enum(IssueEventKind, name="IssueEventKind"))
    status: Mapped[IssueStatus | None] = mapped_column(Enum(IssueStatus, name="IssueStatus"))
    text: Mapped[str | None] = mapped_column(String)
    user_id: Mapped[uuid.UUID | None] = _user()
    user_name: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = _created_at()


class IssueConfirmation(Base):
    __tablename__ = "issue_confirmations"
    __table_args__ = (UniqueConstraint("issue_id", "user_id"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    issue_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("issues.id", ondelete="CASCADE")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = _created_at()


class IssueWithdrawal(Base):
    __tablename__ = "issue_withdrawals"
    __table_args__ = (
        # ISSUE02: one pending request per signal, enforced by the database (also against retries).
        Index(
            "issue_withdrawals_one_pending",
            "issue_id",
            unique=True,
            postgresql_where=text("status = 'PENDING'"),
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    issue_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("issues.id", ondelete="CASCADE"), index=True
    )
    requester_id: Mapped[uuid.UUID | None] = _user()
    requester_name: Mapped[str] = mapped_column(String)
    reason: Mapped[str] = mapped_column(String)
    status: Mapped[WithdrawalStatus] = mapped_column(Enum(WithdrawalStatus, name="WithdrawalStatus"))
    created_at: Mapped[datetime] = _created_at()
    reviewed_at: Mapped[datetime | None] = mapped_column(Timestamp)
    reviewer_id: Mapped[uuid.UUID | None] = _user()

    issue: Mapped[Issue] = relationship()


class Poll(Base):
    __tablename__ = "polls"

    id: Mapped[uuid.UUID] = _uuid_pk()
    # The apartments of this condominium vote (one vote each).
    condominium_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("condominiums.id", ondelete="CASCADE"), index=True
    )
    building_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("buildings.id", ondelete="CASCADE")
    )
    question: Mapped[str] = mapped_column(String)
    closes_at: Mapped[datetime] = mapped_column(Timestamp)
    closed_at: Mapped[datetime | None] = mapped_column(Timestamp)  # closed early by the manager
    created_by_id: Mapped[uuid.UUID | None] = _user()
    created_by_name: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = _created_at()

    options: Mapped[list["PollOption"]] = relationship(order_by="PollOption.position")


class PollOption(Base):
    __tablename__ = "poll_options"

    id: Mapped[uuid.UUID] = _uuid_pk()
    poll_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("polls.id", ondelete="CASCADE"), index=True
    )
    text: Mapped[str] = mapped_column(String)
    position: Mapped[int] = mapped_column(Integer)


class PollVote(Base):
    __tablename__ = "poll_votes"
    # One vote per apartment and poll (the co-owners of an apartment share it).
    __table_args__ = (UniqueConstraint("poll_id", "unit_id"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    poll_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("polls.id", ondelete="CASCADE"), index=True
    )
    unit_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("units.id", ondelete="CASCADE"))
    option_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("poll_options.id", ondelete="CASCADE")
    )
    user_id: Mapped[uuid.UUID | None] = _user()
    created_at: Mapped[datetime] = _created_at()
