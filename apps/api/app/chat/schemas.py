"""Request and response shapes of the chat, contacts and contact sharing."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field

from app.auth.schemas import CamelModel
from app.chat.models import AttachmentKind, ConversationKind, MessageKind

MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
DAILY_ATTACHMENTS = 40  # files one person may upload in 24 hours
DAILY_ATTACHMENT_BYTES = 60 * 1024 * 1024
MAX_PINNED = 3
# The reactions one can choose, in the order the menu shows them.
REACTIONS = ("👍", "❤️", "😂", "😮", "😢", "🙏")


class AttachmentIn(CamelModel):
    filename: str = Field(min_length=1, max_length=200)
    content_type: str = Field(min_length=3, max_length=100)
    data: str = Field(min_length=4, max_length=MAX_ATTACHMENT_BYTES * 4 // 3 + 8)  # base64


class AttachmentOut(CamelModel):
    id: uuid.UUID
    kind: AttachmentKind
    filename: str
    content_type: str
    size: int
    created_at: datetime


class MessageIn(CamelModel):
    # Made by the app before sending; the same id twice is the same message (no double sends).
    client_id: uuid.UUID
    text: str = Field(default="", max_length=4000)
    attachment_id: uuid.UUID | None = None
    reply_to_id: uuid.UUID | None = None  # answering this message of the same conversation


class MessageEditIn(CamelModel):
    text: str = Field(min_length=1, max_length=4000)


class ReactionIn(CamelModel):
    emoji: str | None = None  # None takes my reaction back


class PinIn(CamelModel):
    message_id: uuid.UUID | None = None  # None takes the pinned message down


class QuoteOut(CamelModel):
    """The answered message, as the small quote above an answer."""

    id: uuid.UUID
    sender_name: str
    text: str  # empty when it was hidden or deleted
    attachment_kind: AttachmentKind | None
    hidden: bool


class MentionOut(CamelModel):
    """A neighbour tagged in the text; the app marks „@<name>“ in the bubble."""

    user_id: uuid.UUID
    name: str


class ReactionOut(CamelModel):
    """One emoji under a message: how many chose it, whether I did, and who (first chosen first)."""

    emoji: str
    count: int
    mine: bool
    names: list[str]


class MessageOut(CamelModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    client_id: uuid.UUID
    sender_id: uuid.UUID | None
    sender_name: str  # "Изтрит потребител" after the account is gone
    mine: bool
    kind: MessageKind
    text: str
    attachment: AttachmentOut | None
    created_at: datetime
    hidden: bool  # hidden by the management or deleted by the author: text and attachment are not sent
    deleted: bool = False  # hidden by its own author („Съобщението е изтрито“)
    edited: bool = False  # the author changed the text („редактирано“)
    reply_to: QuoteOut | None = None
    mentions: list[MentionOut] = []
    mentions_all: bool = False  # „@всички“ from the management of the building chat
    mentions_me: bool = False
    reactions: list[ReactionOut] = []


class LastMessageOut(CamelModel):
    sender_name: str
    mine: bool
    text: str
    attachment_kind: AttachmentKind | None
    created_at: datetime


class ConversationOut(CamelModel):
    """One row of the conversation list (Figma 684:1211)."""

    id: uuid.UUID
    kind: ConversationKind
    title: str
    photo_id: uuid.UUID | None
    other_user_id: uuid.UUID | None  # direct chats: the other person
    member_count: int
    last_message: LastMessageOut | None
    last_activity: datetime
    unread_count: int
    manual_unread: bool
    pinned: bool
    muted: bool
    muted_until: datetime | None
    hidden: bool


class ContactOut(CamelModel):
    """A neighbour. Everything after the name is there only if they chose to share it."""

    user_id: uuid.UUID
    full_name: str
    entrances: list[str]
    units: list[str]  # "Ап. 7 · Вход А · ет. 3"
    phone: str | None
    email: str | None
    photo_url: str | None = None  # a profile photo is shown to neighbours like the name
    direct_conversation_id: uuid.UUID | None
    blocked_by_me: bool


class ContactFiltersOut(CamelModel):
    entrances: list[str]
    floors: list[int]
    units: list[str]


class MemberOut(CamelModel):
    user_id: uuid.UUID
    full_name: str
    me: bool


class ConversationDetailOut(CamelModel):
    conversation: ConversationOut
    building_id: uuid.UUID
    members: list[MemberOut]
    contact: ContactOut | None  # direct chats
    blocked: bool  # a direct chat where either side blocked the other: nobody can write
    can_leave: bool
    can_hide: bool
    can_clear: bool
    can_moderate: bool  # the building chat, for its managers
    can_pin: bool  # the building chat: its managers; a group or a direct chat: every member
    pinned_message: MessageOut | None = None


class DirectOut(CamelModel):
    """Whether a direct chat with this neighbour exists yet; it is created by the first message."""

    conversation_id: uuid.UUID | None
    contact: ContactOut


class DirectMessageOut(CamelModel):
    conversation_id: uuid.UUID
    message: MessageOut


class GroupIn(CamelModel):
    name: str = Field(min_length=2, max_length=60)
    member_ids: list[uuid.UUID] = Field(min_length=2, max_length=500)
    photo_id: uuid.UUID | None = None


class StateIn(CamelModel):
    """Only the fields that are sent change."""

    pinned: bool | None = None
    manual_unread: bool | None = None
    hidden: bool | None = None
    mute: Literal["8h", "1w", "forever", "off"] | None = None


class SearchHitOut(CamelModel):
    id: uuid.UUID
    text: str
    sender_name: str
    created_at: datetime


class AnnouncementIn(CamelModel):
    text: str = Field(min_length=2, max_length=2000)


class SharingIn(CamelModel):
    share_entrance: bool
    share_unit: bool
    share_phone: bool
    share_email: bool


class SharingOut(SharingIn):
    phone: str | None  # so the screen can say "add a phone first"


class GroupPhotoIn(CamelModel):
    photo_id: uuid.UUID | None = None  # None removes it; the group shows the people icon again
