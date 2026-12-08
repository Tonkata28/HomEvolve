"""Tables of the building chat (CHAT01–CHAT04, CONTACTS01).

conversation  ── the building chat (one per building, everyone in it), a direct chat of two
                 people, or a group the residents made; it may have one pinned message
member        ── who is in a direct chat or a group (the building chat follows the building)
state         ── what one person did with one conversation: read up to, pinned, marked unread,
                 hid, cleared, muted. Nobody else sees it.
message       ── text and/or one attachment
attachment    ── a photo, video or document, kept in the database like the invoices
block         ── "do not let this person write to me"
reaction      ── one emoji of one person on one message
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, Enum, ForeignKey, Index, Integer, LargeBinary, String, UniqueConstraint, text
from sqlalchemy import text as sql
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import Timestamp
from app.buildings.models import _created_at, _uuid_pk
from app.db import Base


class ConversationKind(enum.StrEnum):
    BUILDING = "BUILDING"  # „Общ чат на сградата“: made automatically, cannot be left or hidden
    DIRECT = "DIRECT"  # two people of the same building
    GROUP = "GROUP"  # made by a resident, only for its members


class MessageKind(enum.StrEnum):
    TEXT = "TEXT"
    ANNOUNCEMENT = "ANNOUNCEMENT"  # from the management, shown highlighted in the building chat (NOT02)


class AttachmentKind(enum.StrEnum):
    IMAGE = "IMAGE"
    VIDEO = "VIDEO"
    DOCUMENT = "DOCUMENT"


def _user_fk(nullable: bool = True) -> Mapped:
    return mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=nullable)


class ChatAttachment(Base):
    __tablename__ = "chat_attachments"

    id: Mapped[uuid.UUID] = _uuid_pk()
    building_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("buildings.id", ondelete="CASCADE"), index=True
    )
    uploaded_by_id: Mapped[uuid.UUID | None] = _user_fk()
    kind: Mapped[AttachmentKind] = mapped_column(Enum(AttachmentKind, name="AttachmentKind"))
    filename: Mapped[str] = mapped_column(String)
    content_type: Mapped[str] = mapped_column(String)
    size: Mapped[int] = mapped_column(Integer)
    data: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = _created_at()


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        # One building chat per building, enforced by the database.
        Index(
            "conversations_one_building_chat",
            "building_id",
            unique=True,
            postgresql_where=text("kind = 'BUILDING'"),
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    building_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("buildings.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[ConversationKind] = mapped_column(Enum(ConversationKind, name="ConversationKind"))
    name: Mapped[str | None] = mapped_column(String)  # groups only
    photo_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("chat_attachments.id", ondelete="SET NULL")
    )
    # "<building>:<smaller user id>:<bigger user id>": the database allows one direct chat per pair.
    direct_key: Mapped[str | None] = mapped_column(String, unique=True)
    created_by_id: Mapped[uuid.UUID | None] = _user_fk()
    created_at: Mapped[datetime] = _created_at()
    # The one message pinned under the header (in the building chat: by the management only).
    pinned_message_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "messages.id", ondelete="SET NULL", use_alter=True, name="conversations_pinned_message_id_fkey"
        ),
    )
    last_message_at: Mapped[datetime | None] = mapped_column(Timestamp)

    members: Mapped[list["ConversationMember"]] = relationship(back_populates="conversation")


class ConversationMember(Base):
    __tablename__ = "conversation_members"
    __table_args__ = (UniqueConstraint("conversation_id", "user_id"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    joined_at: Mapped[datetime] = _created_at()
    left_at: Mapped[datetime | None] = mapped_column(Timestamp)  # left a group: no new messages

    conversation: Mapped[Conversation] = relationship(back_populates="members")


class ConversationState(Base):
    """One person's own view of one conversation. Created the first time it is needed."""

    __tablename__ = "conversation_states"
    __table_args__ = (UniqueConstraint("conversation_id", "user_id"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("conversations.id", ondelete="CASCADE")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    last_read_at: Mapped[datetime | None] = mapped_column(Timestamp)
    manual_unread: Mapped[bool] = mapped_column(Boolean, default=False)
    pinned_at: Mapped[datetime | None] = mapped_column(Timestamp)  # up to three pinned at a time
    hidden_at: Mapped[datetime | None] = mapped_column(Timestamp)  # back in the list with the next message
    cleared_at: Mapped[datetime | None] = mapped_column(Timestamp)  # "Изтрий": older messages are gone for me
    muted_until: Mapped[datetime | None] = mapped_column(Timestamp)


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        Index("messages_conversation_idx", "conversation_id", "created_at"),
        # A second tap on Send, or a retry after a lost answer, carries the same client id (CHAT03).
        UniqueConstraint("sender_id", "client_id", name="messages_once_per_client_id"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("conversations.id", ondelete="CASCADE")
    )
    sender_id: Mapped[uuid.UUID | None] = _user_fk()  # empty after the account is deleted
    client_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    kind: Mapped[MessageKind] = mapped_column(Enum(MessageKind, name="MessageKind"))
    text: Mapped[str] = mapped_column(String, default="")
    attachment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("chat_attachments.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = _created_at()
    # Moderation: hidden by the management in the building chat. The row stays (who wrote what, when),
    # but nobody sees its text any more.
    hidden_at: Mapped[datetime | None] = mapped_column(Timestamp)
    hidden_by_id: Mapped[uuid.UUID | None] = _user_fk()
    edited_at: Mapped[datetime | None] = mapped_column(Timestamp)  # the author changed the text
    # The message this one answers (a quote above it).
    reply_to_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("messages.id", ondelete="SET NULL", name="messages_reply_to_id_fkey")
    )
    # The people tagged in the text („@Мария Иванова“), worked out on send and on edit.
    mention_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(UUID(as_uuid=True)), default=list, server_default=sql("'{}'::uuid[]")
    )
    # „@всички“ by the management of the building chat: everyone in it is tagged.
    mentions_all: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sql("false"))

    attachment: Mapped[ChatAttachment | None] = relationship()


class UserBlock(Base):
    __tablename__ = "user_blocks"
    __table_args__ = (UniqueConstraint("blocker_id", "blocked_id"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    blocker_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    blocked_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    created_at: Mapped[datetime] = _created_at()


class MessageReaction(Base):
    """One emoji of one person on one message; a second choice replaces the first."""

    __tablename__ = "message_reactions"
    __table_args__ = (UniqueConstraint("message_id", "user_id", name="message_reactions_one_per_person"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    message_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("messages.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    emoji: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = _created_at()
