"""The building chat: conversations, messages, contacts and each person's own settings.

Access is checked on every read and write (CHAT02): the building chat is open to everyone who
currently belongs to the building, a direct chat or a group only to its members, and only while
they still belong to the building. After any change the people concerned get a nudge over the
WebSocket (app/realtime.py) and reload.
"""

import base64
import binascii
import re
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings import access
from app.buildings.models import Entrance, Occupancy, Ownership, Person, Unit
from app.chat.models import (
    AttachmentKind,
    ChatAttachment,
    Conversation,
    ConversationKind,
    ConversationMember,
    ConversationState,
    Message,
    MessageKind,
    MessageReaction,
    UserBlock,
)
from app.chat.schemas import (
    DAILY_ATTACHMENT_BYTES,
    DAILY_ATTACHMENTS,
    MAX_ATTACHMENT_BYTES,
    MAX_PINNED,
    REACTIONS,
    AttachmentIn,
    AttachmentOut,
    ContactFiltersOut,
    ContactOut,
    ConversationDetailOut,
    ConversationOut,
    DirectMessageOut,
    DirectOut,
    GroupIn,
    LastMessageOut,
    MemberOut,
    MentionOut,
    MessageEditIn,
    MessageIn,
    MessageOut,
    PinIn,
    QuoteOut,
    ReactionIn,
    ReactionOut,
    SearchHitOut,
    SharingIn,
    SharingOut,
    StateIn,
)
from app.db import utcnow
from app.errors import ApiError, ErrorCode
from app.notifications import service as notifications
from app.notifications.service import Kind
from app.profile.models import NotificationPreference
from app.realtime import hub

BUILDING_CHAT_TITLE = "Общ чат на сградата"
DELETED_USER = "Изтрит потребител"
FOREVER = datetime(9999, 1, 1)
MUTE_FOR = {"8h": timedelta(hours=8), "1w": timedelta(weeks=1)}
TYPES = {
    "image/jpeg": AttachmentKind.IMAGE,
    "image/png": AttachmentKind.IMAGE,
    "image/webp": AttachmentKind.IMAGE,
    "image/gif": AttachmentKind.IMAGE,
    "video/mp4": AttachmentKind.VIDEO,
    "video/webm": AttachmentKind.VIDEO,
    "video/quicktime": AttachmentKind.VIDEO,
    "application/pdf": AttachmentKind.DOCUMENT,
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": AttachmentKind.DOCUMENT,
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": AttachmentKind.DOCUMENT,
    "text/plain": AttachmentKind.DOCUMENT,
}


# --- Conversations ------------------------------------------------------------------------------


def conversations(db: DbSession, user: User, building_id: uuid.UUID) -> list[ConversationOut]:
    """My conversations in this building: pinned first, then by last activity (CHAT01, CHAT04)."""
    _require_building(db, user, building_id)
    building_chat = _building_chat(db, building_id)
    mine = db.scalars(
        select(Conversation)
        .join(ConversationMember, ConversationMember.conversation_id == Conversation.id)
        .where(
            Conversation.building_id == building_id,
            ConversationMember.user_id == user.id,
            ConversationMember.left_at.is_(None),
        )
    ).all()
    rows = [_row(db, user, c) for c in [building_chat, *mine]]
    rows.sort(key=lambda r: r.last_activity, reverse=True)
    pinned = sorted((r for r in rows if r.pinned), key=lambda r: _state_of(db, user, r.id).pinned_at)
    return pinned + [r for r in rows if not r.pinned]


def conversation(db: DbSession, user: User, conversation_id: uuid.UUID) -> ConversationDetailOut:
    """For the conversation header and the information panel."""
    conv = _open(db, user, conversation_id)
    member_ids = _member_ids(db, conv)
    names = _names(db, member_ids)
    contact = None
    blocked = False
    if conv.kind == ConversationKind.DIRECT:
        other = next(i for i in member_ids if i != user.id) if len(member_ids) > 1 else None
        if other is not None:
            contact = _contact(db, user, conv.building_id, db.get(User, other))
            blocked = _blocked_between(db, user.id, other)
    return ConversationDetailOut(
        conversation=_row(db, user, conv),
        building_id=conv.building_id,
        members=sorted(
            (MemberOut(user_id=i, full_name=names.get(i, DELETED_USER), me=i == user.id) for i in member_ids),
            key=lambda m: (not m.me, m.full_name),
        ),
        contact=contact,
        blocked=blocked,
        can_leave=conv.kind == ConversationKind.GROUP,
        can_hide=conv.kind == ConversationKind.GROUP,
        can_clear=conv.kind == ConversationKind.DIRECT,
        can_moderate=conv.kind == ConversationKind.BUILDING and manages_building(db, user, conv.building_id),
        can_pin=_can_pin(db, user, conv),
        pinned_message=_pinned(db, user, conv),
    )


def messages(
    db: DbSession, user: User, conversation_id: uuid.UUID, before: datetime | None, limit: int
) -> list[MessageOut]:
    """Up to `limit` messages before a moment, oldest first. Cleared history stays hidden for me."""
    conv = _open(db, user, conversation_id)
    state = _state_of(db, user, conv.id)
    query = select(Message).where(Message.conversation_id == conv.id)
    if state and state.cleared_at:
        query = query.where(Message.created_at > state.cleared_at)
    if before:
        query = query.where(Message.created_at < before.replace(tzinfo=None))
    page = db.scalars(query.order_by(Message.created_at.desc()).limit(limit)).all()
    return _messages_out(db, user, list(reversed(page)))


def send(db: DbSession, user: User, conversation_id: uuid.UUID, data: MessageIn) -> MessageOut:
    conv = _open(db, user, conversation_id)
    return _send(db, user, conv, data)


def direct(db: DbSession, user: User, building_id: uuid.UUID, other_id: uuid.UUID) -> DirectOut:
    """Opening a chat with a neighbour: the existing one, or none yet (saved only with the first message)."""
    other = _neighbour(db, user, building_id, other_id)
    existing = db.scalar(
        select(Conversation).where(Conversation.direct_key == _direct_key(building_id, user.id, other.id))
    )
    return DirectOut(
        conversation_id=existing.id if existing else None,
        contact=_contact(db, user, building_id, other),
    )


def send_direct(
    db: DbSession, user: User, building_id: uuid.UUID, other_id: uuid.UUID, data: MessageIn
) -> DirectMessageOut:
    """The first message of a direct chat creates it; later ones go to the same chat (one per pair)."""
    other = _neighbour(db, user, building_id, other_id)
    key = _direct_key(building_id, user.id, other.id)
    conv = db.scalar(select(Conversation).where(Conversation.direct_key == key))
    if conv is None:
        try:
            conv = Conversation(
                building_id=building_id, kind=ConversationKind.DIRECT, direct_key=key, created_by_id=user.id
            )
            db.add(conv)
            db.flush()
            db.add_all([ConversationMember(conversation_id=conv.id, user_id=i) for i in (user.id, other.id)])
            db.flush()
        except IntegrityError:
            # The other person started the same chat at the same moment; use theirs.
            db.rollback()
            conv = db.scalar(select(Conversation).where(Conversation.direct_key == key))
    message = _send(db, user, conv, data)
    return DirectMessageOut(conversation_id=conv.id, message=message)


def create_group(db: DbSession, user: User, building_id: uuid.UUID, data: GroupIn) -> ConversationOut:
    """A group of at least three people (me and two neighbours). No roles: everyone is equal."""
    _require_building(db, user, building_id)
    members = set(data.member_ids) - {user.id}
    if len(members) < 2:
        raise _invalid("memberIds", "Избери поне двама съседи")
    if not members <= access.building_user_ids(db, building_id):
        raise _invalid("memberIds", "Може да добавиш само съседи от тази сграда")
    photo = None
    if data.photo_id:
        photo = db.get(ChatAttachment, data.photo_id)
        if photo is None or photo.uploaded_by_id != user.id or photo.kind != AttachmentKind.IMAGE:
            raise _invalid("photoId", "Снимката не е намерена")
    conv = Conversation(
        building_id=building_id,
        kind=ConversationKind.GROUP,
        name=data.name.strip(),
        photo_id=photo.id if photo else None,
        created_by_id=user.id,
        last_message_at=utcnow(),
    )
    db.add(conv)
    db.flush()
    db.add_all([ConversationMember(conversation_id=conv.id, user_id=i) for i in {user.id, *members}])
    notifications.notify(
        db,
        members,
        building_id,
        Kind.CHAT_GROUP_ADDED,
        {"conversationId": str(conv.id), "name": conv.name, "author": user.full_name},
        skip=user.id,
    )
    db.commit()
    hub.publish({user.id, *members}, _event(conv))
    return _row(db, user, conv)


def set_group_photo(
    db: DbSession, user: User, conversation_id: uuid.UUID, photo_id: uuid.UUID | None
) -> ConversationOut:
    """Any member changes or removes the group's photo: a group has no roles (see create_group)."""
    conv = _open(db, user, conversation_id)
    if conv.kind != ConversationKind.GROUP:
        raise _invalid("photoId", "Снимка се сменя само на група")
    photo = None
    if photo_id:
        photo = db.get(ChatAttachment, photo_id)
        if photo is None or photo.uploaded_by_id != user.id or photo.kind != AttachmentKind.IMAGE:
            raise _invalid("photoId", "Снимката не е намерена")
    conv.photo_id = photo.id if photo else None
    db.commit()
    hub.publish(_member_ids(db, conv), _event(conv))
    return _row(db, user, conv)


def update_state(db: DbSession, user: User, conversation_id: uuid.UUID, data: StateIn) -> ConversationOut:
    """Pin, mark unread, hide or mute: only for me (CHAT04)."""
    conv = _open(db, user, conversation_id)
    state = _ensure_state(db, user, conv.id)
    now = utcnow()
    if data.pinned is not None:
        if data.pinned and state.pinned_at is None:
            pinned = db.scalar(
                select(func.count())
                .select_from(ConversationState)
                .join(Conversation, Conversation.id == ConversationState.conversation_id)
                .where(
                    ConversationState.user_id == user.id,
                    ConversationState.pinned_at.is_not(None),
                    Conversation.building_id == conv.building_id,
                )
            )
            if pinned >= MAX_PINNED:
                raise ApiError(
                    409,
                    ErrorCode.VALIDATION_FAILED,
                    "Too many pinned",
                    {"_": "Може да закачиш до 3 разговора"},
                )
            state.pinned_at = now
        elif not data.pinned:
            state.pinned_at = None
    if data.manual_unread is not None:
        state.manual_unread = data.manual_unread
    if data.hidden is not None:
        if conv.kind != ConversationKind.GROUP:
            # The building chat can never disappear; a direct chat is removed with "Изтрий" instead.
            raise ApiError(409, ErrorCode.FORBIDDEN, "Only groups can be hidden")
        state.hidden_at = now if data.hidden else None
    if data.mute is not None:
        state.muted_until = (
            None if data.mute == "off" else FOREVER if data.mute == "forever" else now + MUTE_FOR[data.mute]
        )
    db.commit()
    return _row(db, user, conv)


def mark_read(db: DbSession, user: User, conversation_id: uuid.UUID) -> None:
    conv = _open(db, user, conversation_id)
    state = _ensure_state(db, user, conv.id)
    state.last_read_at = utcnow()
    state.manual_unread = False
    notifications.mark_chat_read(db, user.id, conv.id)
    db.commit()
    hub.publish({user.id}, _event(conv))  # my other devices update their badges


def clear(db: DbSession, user: User, conversation_id: uuid.UUID) -> None:
    """ "Изтрий" a direct chat: gone from my list and history, never from the other person's."""
    conv = _open(db, user, conversation_id)
    if conv.kind != ConversationKind.DIRECT:
        raise ApiError(409, ErrorCode.FORBIDDEN, "Only direct chats can be deleted")
    state = _ensure_state(db, user, conv.id)
    state.cleared_at = state.hidden_at = utcnow()
    state.pinned_at = None
    state.manual_unread = False
    db.commit()


def leave(db: DbSession, user: User, conversation_id: uuid.UUID) -> None:
    """Leaving a group: no new messages for me; the group goes on for the others."""
    conv = _open(db, user, conversation_id)
    if conv.kind != ConversationKind.GROUP:
        raise ApiError(409, ErrorCode.FORBIDDEN, "Only groups can be left")
    member = db.scalar(
        select(ConversationMember).where(
            ConversationMember.conversation_id == conv.id, ConversationMember.user_id == user.id
        )
    )
    member.left_at = utcnow()
    db.commit()
    hub.publish(_member_ids(db, conv) | {user.id}, _event(conv))


def search(db: DbSession, user: User, conversation_id: uuid.UUID, query: str) -> list[SearchHitOut]:
    """Search inside one conversation only, in the history I can see."""
    conv = _open(db, user, conversation_id)
    text = query.strip()
    if len(text) < 2:
        return []
    state = _state_of(db, user, conv.id)
    found = select(Message).where(
        Message.conversation_id == conv.id, Message.text != "", Message.hidden_at.is_(None)
    )
    if state and state.cleared_at:
        found = found.where(Message.created_at > state.cleared_at)
    # Compared in Python: casefold() knows Cyrillic capitals everywhere, while the database's
    # ILIKE depends on how PostgreSQL was installed (with the "C" locale it does not).
    needle = text.casefold()
    recent = db.scalars(found.order_by(Message.created_at.desc()).limit(5000))
    hits = [m for m in recent if needle in m.text.casefold()][:100]
    names = _names(db, {m.sender_id for m in hits if m.sender_id})
    return [
        SearchHitOut(id=m.id, text=m.text, sender_name=_sender(m, names), created_at=_utc(m.created_at))
        for m in hits
    ]


def attachments(db: DbSession, user: User, conversation_id: uuid.UUID) -> list[AttachmentOut]:
    """„Снимки и файлове“ of a conversation, newest first."""
    conv = _open(db, user, conversation_id)
    state = _state_of(db, user, conv.id)
    query = (
        select(ChatAttachment)
        .join(Message, Message.attachment_id == ChatAttachment.id)
        .where(Message.conversation_id == conv.id, Message.hidden_at.is_(None))
    )
    if state and state.cleared_at:
        query = query.where(Message.created_at > state.cleared_at)
    return [_attachment_out(a) for a in db.scalars(query.order_by(Message.created_at.desc()))]


# --- Attachments --------------------------------------------------------------------------------


def upload(db: DbSession, user: User, building_id: uuid.UUID, data: AttachmentIn) -> AttachmentOut:
    """A photo, video or document, saved before the message is sent (picking a file never sends it)."""
    _require_building(db, user, building_id)
    kind = TYPES.get(data.content_type)
    if kind is None:
        raise _invalid("file", "Този вид файл не се поддържа")
    try:
        content = base64.b64decode(data.data, validate=True)
    except (binascii.Error, ValueError):
        raise _invalid("file", "Файлът не можа да се прочете") from None
    if len(content) > MAX_ATTACHMENT_BYTES:
        raise _invalid("file", "Файлът е по-голям от 10 MB")
    # Files live in the database (0.5 GB on the free plan): a daily cap per person keeps one
    # account from filling it. Generous for a real chat, far too little to fill the database.
    count, total = db.execute(
        select(func.count(ChatAttachment.id), func.coalesce(func.sum(ChatAttachment.size), 0)).where(
            ChatAttachment.uploaded_by_id == user.id,
            ChatAttachment.created_at > utcnow() - timedelta(days=1),
        )
    ).one()
    if count >= DAILY_ATTACHMENTS or total + len(content) > DAILY_ATTACHMENT_BYTES:
        raise ApiError(429, ErrorCode.RATE_LIMITED, "Too many files today", {"file": "Опитай отново утре"})
    attachment = ChatAttachment(
        building_id=building_id,
        uploaded_by_id=user.id,
        kind=kind,
        filename=data.filename,
        content_type=data.content_type,
        size=len(content),
        data=content,
    )
    db.add(attachment)
    db.commit()
    return _attachment_out(attachment)


def attachment_file(db: DbSession, user: User, attachment_id: uuid.UUID) -> ChatAttachment:
    """Only for people who can see a conversation that contains it (or who uploaded it)."""
    attachment = db.get(ChatAttachment, attachment_id)
    if attachment is None:
        raise _not_found()
    if attachment.uploaded_by_id == user.id:
        return attachment
    holders = db.scalars(
        select(Conversation)
        .outerjoin(Message, Message.conversation_id == Conversation.id)
        .where(
            or_(
                # A hidden or deleted message no longer shares its file.
                (Message.attachment_id == attachment.id) & Message.hidden_at.is_(None),
                Conversation.photo_id == attachment.id,
            )
        )
        .distinct()
    ).all()
    if any(_can_see(db, user, c) for c in holders):
        return attachment
    # A signal's photo is for everyone in the building (app/community).
    from app.community.models import Issue

    if db.scalar(select(Issue.id).where(Issue.photo_id == attachment.id)) and access.in_building(
        db, user, attachment.building_id
    ):
        return attachment
    raise _not_found()


# --- Contacts, blocking and sharing ----------------------------------------------------------------


def contacts(
    db: DbSession,
    user: User,
    building_id: uuid.UUID,
    query: str | None = None,
    entrance: str | None = None,
    floor: int | None = None,
    unit: str | None = None,
) -> list[ContactOut]:
    """Neighbours in this building, A–Z (CONTACTS01). Filters use only what people chose to share,
    so trying filter after filter cannot reveal a hidden apartment."""
    _require_building(db, user, building_id)
    people = db.scalars(
        select(User).where(User.id.in_(access.building_user_ids(db, building_id) - {user.id}))
    ).all()
    result = []
    needle = (query or "").strip().lower()
    for person in sorted(people, key=lambda p: p.full_name.lower()):
        if needle and needle not in person.full_name.lower():
            continue
        places = _places(db, building_id, person.id)
        if entrance and not (person.share_entrance and any(e == entrance for e, _, _ in places)):
            continue
        if floor is not None and not (person.share_unit and any(f == floor for _, f, _ in places)):
            continue
        if unit and not (person.share_unit and any(n == unit for _, _, n in places)):
            continue
        result.append(_contact(db, user, building_id, person, places))
    return result


def contact_filters(db: DbSession, user: User, building_id: uuid.UUID) -> ContactFiltersOut:
    """Entrances, floors and apartments of the building itself (the structure is not private)."""
    _require_building(db, user, building_id)
    rows = db.execute(
        select(Entrance.name, Unit.floor, Unit.number)
        .join(Unit, Unit.entrance_id == Entrance.id)
        .where(Entrance.building_id == building_id)
        .order_by(Entrance.sort_order, Unit.sort_order)
    ).all()
    return ContactFiltersOut(
        entrances=list(dict.fromkeys(r[0] for r in rows)),
        floors=sorted({r[1] for r in rows}),
        units=list(dict.fromkeys(r[2] for r in rows)),
    )


def block(db: DbSession, user: User, other_id: uuid.UUID, on: bool) -> None:
    existing = db.scalar(
        select(UserBlock).where(UserBlock.blocker_id == user.id, UserBlock.blocked_id == other_id)
    )
    if on and existing is None and other_id != user.id:
        db.add(UserBlock(blocker_id=user.id, blocked_id=other_id))
    elif not on and existing is not None:
        db.delete(existing)
    db.commit()


def sharing(db: DbSession, user: User) -> SharingOut:
    return SharingOut(
        share_entrance=user.share_entrance,
        share_unit=user.share_unit,
        share_phone=user.share_phone,
        share_email=user.share_email,
        phone=user.phone,
    )


def set_sharing(db: DbSession, user: User, data: SharingIn) -> SharingOut:
    user = db.get(User, user.id)
    user.share_entrance = data.share_entrance
    user.share_unit = data.share_unit
    user.share_phone = data.share_phone
    user.share_email = data.share_email
    db.commit()
    return sharing(db, user)


# --- Announcements and moderation (the management) ----------------------------------------------


def manages_building(db: DbSession, user: User, building_id: uuid.UUID) -> bool:
    from app.buildings.models import Condominium

    condominiums = db.scalars(select(Condominium.id).where(Condominium.building_id == building_id))
    return any(access.is_manager(db, user, c) for c in condominiums)


def post_announcement(db: DbSession, user: User, building_id: uuid.UUID, text: str) -> MessageOut:
    """„Обявление“ (NOT02): only a manager of the building."""
    if not manages_building(db, user, building_id):
        raise _not_found()
    message = announce(db, user, building_id, text)
    notifications.notify(
        db,
        access.building_user_ids(db, building_id),
        building_id,
        Kind.ANNOUNCEMENT,
        {"text": text[:160], "author": user.full_name},
        skip=user.id,
    )
    db.commit()
    return message


def hide_message(db: DbSession, user: User, message_id: uuid.UUID) -> MessageOut:
    """Moderation of the building chat: the message stays in the database but shows as hidden."""
    message = db.get(Message, message_id)
    conv = db.get(Conversation, message.conversation_id) if message else None
    if (
        conv is None
        or conv.kind != ConversationKind.BUILDING
        or not manages_building(db, user, conv.building_id)
    ):
        raise _not_found()
    if message.hidden_at is None:
        message.hidden_at = utcnow()
        message.hidden_by_id = user.id
        _unpin(conv, message)
        notifications.forget_chat_message(db, message.id)
        db.commit()
        hub.publish(_member_ids(db, conv), _event(conv))
    return _messages_out(db, user, [message])[0]


def delete_message(db: DbSession, user: User, message_id: uuid.UUID) -> MessageOut:
    """The author takes back their own message, in any chat they can still see.

    Like moderation, the row stays (who wrote, when) but its text and file are no longer sent;
    everyone sees „Съобщението е изтрито“. Nobody else can delete it: the management of the
    building chat hides a neighbour's message instead (hide_message).
    """
    message, conv = _own_message(db, user, message_id, "Можеш да изтриеш само свое съобщение")
    if message.hidden_at is None:
        message.hidden_at = utcnow()
        message.hidden_by_id = user.id
        _unpin(conv, message)
        notifications.forget_chat_message(db, message.id)
        db.commit()
        hub.publish(_member_ids(db, conv), _event(conv))
    return _messages_out(db, user, [message])[0]


def edit_message(db: DbSession, user: User, message_id: uuid.UUID, data: MessageEditIn) -> MessageOut:
    """The author changes the text of their own message, in any chat; it shows „редактирано“."""
    message, conv = _own_message(db, user, message_id, "Можеш да редактираш само свое съобщение")
    if message.hidden_at is not None:
        raise ApiError(409, ErrorCode.FORBIDDEN, "Message is gone", {"_": "Съобщението вече е изтрито"})
    _refuse_if_blocked(db, user, conv)
    text = data.text.strip()
    if not text:
        raise _invalid("text", "Напиши съобщение")
    if text != message.text:
        before = _tagged(db, conv, message)
        message.text = text
        message.edited_at = utcnow()
        message.mention_ids = _mentions(db, conv, user.id, text)
        message.mentions_all = _mentions_everyone(db, conv, user, text)
        notifications.edit_chat_message(db, message.id, text)
        # Someone tagged only now hears about it once; those tagged before are not told again.
        _notify_mentions(db, user, conv, message, _tagged(db, conv, message) - before)
        db.commit()
        hub.publish(_member_ids(db, conv), _event(conv))
    return _messages_out(db, user, [message])[0]


def react(db: DbSession, user: User, message_id: uuid.UUID, data: ReactionIn) -> MessageOut:
    """My one reaction to a message in a chat I can see: set, replace, or take back (emoji None).

    Anyone who can read the message may react, except in a direct chat where one blocked the other.
    A hidden or deleted message takes no reactions.
    """
    message = db.get(Message, message_id)
    conv = db.get(Conversation, message.conversation_id) if message else None
    if conv is None or not _can_see(db, user, conv):
        raise _not_found()
    if message.hidden_at is not None:
        raise ApiError(409, ErrorCode.FORBIDDEN, "Message is gone", {"_": "Съобщението вече е изтрито"})
    state = _state_of(db, user, conv.id)
    if state and state.cleared_at and message.created_at <= state.cleared_at:
        raise _not_found()
    _refuse_if_blocked(db, user, conv)
    if data.emoji is not None and data.emoji not in REACTIONS:
        raise _invalid("emoji", "Тази реакция не се поддържа")
    mine = db.scalar(
        select(MessageReaction).where(
            MessageReaction.message_id == message.id, MessageReaction.user_id == user.id
        )
    )
    changed = False
    if data.emoji is None:
        if mine is not None:
            db.delete(mine)
            changed = True
    elif mine is None:
        db.add(MessageReaction(message_id=message.id, user_id=user.id, emoji=data.emoji))
        changed = True
    elif mine.emoji != data.emoji:
        mine.emoji = data.emoji
        mine.created_at = utcnow()
        changed = True
    if changed:
        _tell_author(db, user, conv, message, data.emoji)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()  # the same person reacted twice at the same moment; the first one stays
        hub.publish(_member_ids(db, conv), _event(conv))
    return _messages_out(db, user, [message])[0]


def _tell_author(db: DbSession, user: User, conv: Conversation, message: Message, emoji: str | None) -> None:
    """„<човек> реагира с 👍 на съобщението ти“ to the author, once per person and message.

    Another emoji changes the same notification (no second push); taking the reaction back removes
    it. Nothing for my own message, for an author who left, muted the chat or blocked me.
    """
    author = message.sender_id
    existing = notifications.reaction_notice(db, message.id, user.id)
    if emoji is None:
        if existing is not None:
            notifications.forget(db, existing)
        return
    if existing is not None:
        notifications.update_params(db, existing, {"emoji": emoji})
        return
    if author is None or author == user.id or message.kind == MessageKind.ANNOUNCEMENT:
        return
    if author not in _member_ids(db, conv) or author not in access.building_user_ids(db, conv.building_id):
        return
    if author in _muted(db, conv, {author}) or _blocked_between(db, author, user.id):
        return
    notifications.notify(
        db,
        {author},
        conv.building_id,
        Kind.CHAT_REACTION,
        {
            "conversationId": str(conv.id),
            "messageId": str(message.id),
            "byId": str(user.id),
            "author": user.full_name,
            "emoji": emoji,
            "text": message.text[:160],
        },
    )


def typing_audience(
    db: DbSession, user_id: uuid.UUID, conversation_id: uuid.UUID
) -> tuple[set[uuid.UUID], str] | None:
    """Who sees „<име> пише…“ when I type here, and my name; None if I may not write here."""
    user = db.get(User, user_id)
    conv = db.get(Conversation, conversation_id)
    if user is None or conv is None or not _can_see(db, user, conv):
        return None
    if conv.kind == ConversationKind.DIRECT:
        other = next((i for i in _member_ids(db, conv) if i != user.id), None)
        if other is not None and _blocked_between(db, user.id, other):
            return None
    return _member_ids(db, conv) - {user.id}, user.full_name


def pin_message(db: DbSession, user: User, conversation_id: uuid.UUID, data: PinIn) -> ConversationDetailOut:
    """Pins one message under the header for everyone, or takes it down (message_id None).

    The building chat: only its management. A group or a direct chat: any member (no roles there).
    """
    conv = _open(db, user, conversation_id)
    if not _can_pin(db, user, conv):
        raise ApiError(
            403,
            ErrorCode.FORBIDDEN,
            "Only the management pins",
            {"_": "В общия чат закача само управлението"},
        )
    if data.message_id is not None:
        message = db.get(Message, data.message_id)
        if message is None or message.conversation_id != conv.id or message.hidden_at is not None:
            raise _invalid("messageId", "Съобщението не е намерено")
    if conv.pinned_message_id != data.message_id:
        conv.pinned_message_id = data.message_id
        db.commit()
        hub.publish(_member_ids(db, conv), _event(conv))
    return conversation(db, user, conv.id)


def announce(db: DbSession, user: User, building_id: uuid.UUID, text: str) -> MessageOut:
    """A message from the management into the building chat, shown highlighted (NOT02)."""
    conv = _building_chat(db, building_id)
    return _send(db, user, conv, MessageIn(client_id=uuid.uuid4(), text=text), kind=MessageKind.ANNOUNCEMENT)


# --- Helpers ------------------------------------------------------------------------------------


def _send(
    db: DbSession, user: User, conv: Conversation, data: MessageIn, kind: MessageKind = MessageKind.TEXT
) -> MessageOut:
    text = data.text.strip()
    if not text and data.attachment_id is None:
        raise _invalid("text", "Напиши съобщение или прикачи файл")
    # The same client id again (double tap, retry): return the message that was already saved.
    existing = db.scalar(
        select(Message).where(Message.sender_id == user.id, Message.client_id == data.client_id)
    )
    if existing is not None:
        return _messages_out(db, user, [existing])[0]
    _refuse_if_blocked(db, user, conv)
    if data.reply_to_id is not None:
        original = db.get(Message, data.reply_to_id)
        if original is None or original.conversation_id != conv.id or original.hidden_at is not None:
            raise _invalid("replyToId", "Съобщението, на което отговаряш, не е намерено")
    attachment = None
    if data.attachment_id:
        attachment = db.get(ChatAttachment, data.attachment_id)
        if (
            attachment is None
            or attachment.uploaded_by_id != user.id
            or attachment.building_id != conv.building_id
        ):
            raise _invalid("attachmentId", "Прикаченият файл не е намерен")
    now = utcnow()
    message = Message(
        conversation_id=conv.id,
        sender_id=user.id,
        client_id=data.client_id,
        kind=kind,
        text=text,
        attachment_id=attachment.id if attachment else None,
        reply_to_id=data.reply_to_id,
        mention_ids=_mentions(db, conv, user.id, text),
        mentions_all=_mentions_everyone(db, conv, user, text),
        created_at=now,
    )
    db.add(message)
    conv.last_message_at = now
    state = _ensure_state(db, user, conv.id)
    state.last_read_at = now  # my own message is read
    state.hidden_at = None
    if kind != MessageKind.ANNOUNCEMENT:
        db.flush()
        recipients = _member_ids(db, conv) & access.building_user_ids(db, conv.building_id) - {user.id}
        muted = _muted(db, conv, recipients)
        # A tagged neighbour hears about it even in a muted chat (that is what tagging is for);
        # they get „спомена те“ instead of the ordinary message notification.
        tagged = _notify_mentions(db, user, conv, message, _tagged(db, conv, message))
        notifications.notify(
            db,
            recipients - muted - tagged,
            conv.building_id,
            Kind.CHAT_MESSAGE,
            {
                "conversationId": str(conv.id),
                "messageId": str(message.id),
                "author": user.full_name,
                "text": text[:160],
            },
        )
    db.commit()
    hub.publish(_member_ids(db, conv), _event(conv))
    return _messages_out(db, user, [message])[0]


def _row(db: DbSession, user: User, conv: Conversation) -> ConversationOut:
    state = _state_of(db, user, conv.id)
    cleared = state.cleared_at if state else None
    visible = select(Message).where(Message.conversation_id == conv.id)
    if cleared:
        visible = visible.where(Message.created_at > cleared)
    last = db.scalar(visible.order_by(Message.created_at.desc()).limit(1))
    read_from = max(filter(None, [state.last_read_at if state else None, cleared]), default=None)
    unread_query = (
        select(func.count())
        .select_from(Message)
        .where(
            Message.conversation_id == conv.id, or_(Message.sender_id.is_(None), Message.sender_id != user.id)
        )
    )
    if read_from:
        unread_query = unread_query.where(Message.created_at > read_from)
    member_ids = _member_ids(db, conv)
    names = _names(db, member_ids | ({last.sender_id} if last and last.sender_id else set()))
    other = (
        next((i for i in member_ids if i != user.id), None) if conv.kind == ConversationKind.DIRECT else None
    )
    title = (
        BUILDING_CHAT_TITLE
        if conv.kind == ConversationKind.BUILDING
        else conv.name or ""
        if conv.kind == ConversationKind.GROUP
        else names.get(other, DELETED_USER)
    )
    now = utcnow()
    muted_until = state.muted_until if state and state.muted_until and state.muted_until > now else None
    hidden = bool(state and state.hidden_at and (last is None or last.created_at <= state.hidden_at))
    activity = last.created_at if last else conv.last_message_at or conv.created_at
    return ConversationOut(
        id=conv.id,
        kind=conv.kind,
        title=title,
        photo_id=conv.photo_id,
        other_user_id=other,
        member_count=len(member_ids),
        last_message=LastMessageOut(
            sender_name=_sender(last, names),
            mine=last.sender_id == user.id,
            text="" if last.hidden_at else last.text,
            attachment_kind=last.attachment.kind if last.attachment else None,
            created_at=_utc(last.created_at),
        )
        if last
        else None,
        last_activity=_utc(activity),
        unread_count=db.scalar(unread_query),
        manual_unread=bool(state and state.manual_unread),
        pinned=bool(state and state.pinned_at),
        muted=muted_until is not None,
        muted_until=_utc(muted_until) if muted_until and muted_until != FOREVER else None,
        hidden=hidden,
    )


def _muted(db: DbSession, conv: Conversation, user_ids: set[uuid.UUID]) -> set[uuid.UUID]:
    """Who of these muted this conversation, or the whole building chat in their settings."""
    muted = set(
        db.scalars(
            select(ConversationState.user_id).where(
                ConversationState.conversation_id == conv.id,
                ConversationState.muted_until > utcnow(),
            )
        )
    )
    if conv.kind == ConversationKind.BUILDING and user_ids:
        muted |= {
            p.user_id
            for p in db.scalars(
                select(NotificationPreference).where(
                    NotificationPreference.building_id == conv.building_id,
                    NotificationPreference.user_id.in_(user_ids),
                )
            )
            if p.settings.get("muteChat") is True
        }
    return muted


EVERYONE = "всички"  # „@всички“: the management tags the whole building chat


def _mentions_everyone(db: DbSession, conv: Conversation, sender: User, text: str) -> bool:
    """„@всички“ counts only in the building chat and only from its management."""
    return (
        conv.kind == ConversationKind.BUILDING
        and re.search(r"(?<!\w)@" + EVERYONE + r"(?!\w)", text.casefold()) is not None
        and manages_building(db, sender, conv.building_id)
    )


def _tagged(db: DbSession, conv: Conversation, message: Message) -> set[uuid.UUID]:
    """Everyone a message tags: the named people, or the whole chat for „@всички“."""
    if message.mentions_all:
        return _member_ids(db, conv) - {message.sender_id}
    return set(message.mention_ids or [])


def _mentions(db: DbSession, conv: Conversation, sender_id: uuid.UUID, text: str) -> list[uuid.UUID]:
    """Who „@<full name>“ in the text points at: members of this group or of the building chat.

    A direct chat has nobody else to tag. Capitals do not matter (casefold knows Cyrillic); the name
    must not run on into a longer word („@Мария Иванова,“ tags her, „@Мария Ивановска“ does not).
    """
    if conv.kind == ConversationKind.DIRECT or "@" not in text:
        return []
    names = _names(db, _member_ids(db, conv) - {sender_id})
    folded = text.casefold()
    found = []
    for user_id, name in names.items():
        pattern = r"(?<!\w)@" + re.escape(name.casefold()) + r"(?!\w)"
        if name.strip() and re.search(pattern, folded):
            found.append(user_id)
    return sorted(found, key=str)


def _notify_mentions(
    db: DbSession, user: User, conv: Conversation, message: Message, mentioned: set[uuid.UUID]
) -> set[uuid.UUID]:
    """„<автор> те спомена“ to the tagged people who still belong here and did not block the author.

    Returns who was told, so they do not also get the ordinary message notification.
    """
    if not mentioned or message.kind == MessageKind.ANNOUNCEMENT:
        return set()
    blocked_me = set(db.scalars(select(UserBlock.blocker_id).where(UserBlock.blocked_id == user.id)))
    told = mentioned & _member_ids(db, conv) & access.building_user_ids(db, conv.building_id) - blocked_me
    told -= {user.id}
    notifications.notify(
        db,
        told,
        conv.building_id,
        Kind.CHAT_MENTION,
        {
            "conversationId": str(conv.id),
            "messageId": str(message.id),
            "author": user.full_name,
            "text": message.text[:160],
        },
    )
    return told


def _refuse_if_blocked(db: DbSession, user: User, conv: Conversation) -> None:
    """A direct chat where either side blocked the other: nobody writes, nobody edits."""
    if conv.kind != ConversationKind.DIRECT:
        return
    other = next((i for i in _member_ids(db, conv) if i != user.id), None)
    if other is not None and _blocked_between(db, user.id, other):
        raise ApiError(
            403,
            ErrorCode.FORBIDDEN,
            "Blocked",
            {"_": "Не можете да си пишете: единият е блокирал другия"},
        )


def _own_message(
    db: DbSession, user: User, message_id: uuid.UUID, refusal: str
) -> tuple[Message, Conversation]:
    """My own message in a chat I can still see. Someone else's: refused; an unknown one: not found."""
    message = db.get(Message, message_id)
    conv = db.get(Conversation, message.conversation_id) if message else None
    if conv is None or not _can_see(db, user, conv):
        raise _not_found()
    if message.sender_id != user.id:
        raise ApiError(403, ErrorCode.FORBIDDEN, "Not your message", {"_": refusal})
    return message, conv


def _can_pin(db: DbSession, user: User, conv: Conversation) -> bool:
    if conv.kind == ConversationKind.BUILDING:
        return manages_building(db, user, conv.building_id)
    return True  # a group or a direct chat: every member, as everything else there


def _unpin(conv: Conversation, message: Message) -> None:
    if conv.pinned_message_id == message.id:
        conv.pinned_message_id = None


def _pinned(db: DbSession, user: User, conv: Conversation) -> MessageOut | None:
    """The pinned message, unless it is gone or older than the history I cleared."""
    if conv.pinned_message_id is None:
        return None
    message = db.get(Message, conv.pinned_message_id)
    state = _state_of(db, user, conv.id)
    if message is None or message.hidden_at is not None:
        return None
    if state and state.cleared_at and message.created_at <= state.cleared_at:
        return None
    return _messages_out(db, user, [message])[0]


def _messages_out(db: DbSession, user: User, page: list[Message]) -> list[MessageOut]:
    """Messages with their senders' names and the quotes of the messages they answer."""
    quoted_ids = {m.reply_to_id for m in page if m.reply_to_id}
    quoted = (
        {q.id: q for q in db.scalars(select(Message).where(Message.id.in_(quoted_ids)))} if quoted_ids else {}
    )
    reactions: dict[uuid.UUID, list[MessageReaction]] = {}
    ids = [m.id for m in page if m.hidden_at is None]
    if ids:
        for reaction in db.scalars(
            select(MessageReaction)
            .where(MessageReaction.message_id.in_(ids))
            .order_by(MessageReaction.created_at, MessageReaction.id)
        ):
            reactions.setdefault(reaction.message_id, []).append(reaction)
    senders = {m.sender_id for m in page} | {q.sender_id for q in quoted.values()}
    tagged = {i for m in page for i in (m.mention_ids or [])}
    reactors = {r.user_id for rows in reactions.values() for r in rows}
    names = _names(db, senders | tagged | reactors | {user.id})
    return [
        _message_out(
            m, user, names, quoted.get(m.reply_to_id) if m.reply_to_id else None, reactions.get(m.id, [])
        )
        for m in page
    ]


def _reactions_out(rows: list[MessageReaction], user: User, names: dict[uuid.UUID, str]) -> list[ReactionOut]:
    """Grouped by emoji, in the order each emoji was first chosen."""
    grouped: dict[str, list[MessageReaction]] = {}
    for row in rows:
        grouped.setdefault(row.emoji, []).append(row)
    return [
        ReactionOut(
            emoji=emoji,
            count=len(group),
            mine=any(r.user_id == user.id for r in group),
            names=[names.get(r.user_id, DELETED_USER) for r in group],
        )
        for emoji, group in grouped.items()
    ]


def _quote_out(message: Message, names: dict[uuid.UUID, str]) -> QuoteOut:
    hidden = message.hidden_at is not None
    return QuoteOut(
        id=message.id,
        sender_name=_sender(message, names),
        text="" if hidden else message.text,
        attachment_kind=message.attachment.kind if message.attachment and not hidden else None,
        hidden=hidden,
    )


def _message_out(
    message: Message,
    user: User,
    names: dict[uuid.UUID, str],
    quoted: Message | None = None,
    reactions: list[MessageReaction] | None = None,
) -> MessageOut:
    hidden = message.hidden_at is not None
    tagged = [] if hidden else list(message.mention_ids or [])
    everyone = message.mentions_all and not hidden
    return MessageOut(
        id=message.id,
        conversation_id=message.conversation_id,
        client_id=message.client_id,
        sender_id=message.sender_id,
        sender_name=_sender(message, names),
        mine=message.sender_id == user.id,
        kind=message.kind,
        text="" if hidden else message.text,
        attachment=_attachment_out(message.attachment) if message.attachment and not hidden else None,
        created_at=_utc(message.created_at),
        hidden=hidden,
        # Taken back by its author rather than hidden by the management.
        deleted=hidden and message.sender_id is not None and message.hidden_by_id == message.sender_id,
        edited=message.edited_at is not None and not hidden,
        reply_to=_quote_out(quoted, names) if quoted is not None and not hidden else None,
        mentions=[MentionOut(user_id=i, name=names[i]) for i in tagged if i in names],
        mentions_all=everyone,
        mentions_me=user.id in tagged or (everyone and message.sender_id != user.id),
        reactions=[] if hidden else _reactions_out(reactions or [], user, names),
    )


def _contact(
    db: DbSession, user: User, building_id: uuid.UUID, person: User, places: list | None = None
) -> ContactOut:
    places = places if places is not None else _places(db, building_id, person.id)
    existing = db.scalar(
        select(Conversation.id).where(Conversation.direct_key == _direct_key(building_id, user.id, person.id))
    )
    return ContactOut(
        user_id=person.id,
        full_name=person.full_name,
        entrances=sorted({e for e, _, _ in places}) if person.share_entrance else [],
        units=[f"Ап. {n} · Вход {e} · ет. {f}" for e, f, n in places] if person.share_unit else [],
        phone=person.phone if person.share_phone else None,
        email=person.email if person.share_email else None,
        photo_url=f"/images/{person.photo_id}" if person.photo_id else None,
        direct_conversation_id=existing,
        blocked_by_me=bool(
            db.scalar(
                select(UserBlock.id).where(UserBlock.blocker_id == user.id, UserBlock.blocked_id == person.id)
            )
        ),
    )


def _places(db: DbSession, building_id: uuid.UUID, user_id: uuid.UUID) -> list[tuple[str, int, str]]:
    """(entrance, floor, apartment) of everything the person owns or lives in, in this building."""
    rows = []
    for table in (Ownership, Occupancy):
        rows += db.execute(
            select(Entrance.name, Unit.floor, Unit.number)
            .join(Unit, Unit.entrance_id == Entrance.id)
            .join(table, table.unit_id == Unit.id)
            .join(Person, Person.id == table.person_id)
            .where(Entrance.building_id == building_id, table.ended_at.is_(None), Person.user_id == user_id)
        ).all()
    return sorted(set(map(tuple, rows)))


def _building_chat(db: DbSession, building_id: uuid.UUID) -> Conversation:
    """The building chat exists for every building; it is made the first time someone looks."""
    conv = db.scalar(
        select(Conversation).where(
            Conversation.building_id == building_id, Conversation.kind == ConversationKind.BUILDING
        )
    )
    if conv is None:
        try:
            conv = Conversation(building_id=building_id, kind=ConversationKind.BUILDING)
            db.add(conv)
            db.commit()
        except IntegrityError:
            db.rollback()  # made at the same moment by another request
            conv = db.scalar(
                select(Conversation).where(
                    Conversation.building_id == building_id, Conversation.kind == ConversationKind.BUILDING
                )
            )
    return conv


def _member_ids(db: DbSession, conv: Conversation) -> set[uuid.UUID]:
    if conv.kind == ConversationKind.BUILDING:
        return access.building_user_ids(db, conv.building_id)
    return set(
        db.scalars(
            select(ConversationMember.user_id).where(
                ConversationMember.conversation_id == conv.id, ConversationMember.left_at.is_(None)
            )
        )
    )


def _can_see(db: DbSession, user: User, conv: Conversation) -> bool:
    if not access.in_building(db, user, conv.building_id):
        return False  # left the building: no access to any of its chats (CHAT02)
    return conv.kind == ConversationKind.BUILDING or user.id in _member_ids(db, conv)


def _open(db: DbSession, user: User, conversation_id: uuid.UUID) -> Conversation:
    conv = db.get(Conversation, conversation_id)
    if conv is None or not _can_see(db, user, conv):
        raise _not_found()
    return conv


def _neighbour(db: DbSession, user: User, building_id: uuid.UUID, other_id: uuid.UUID) -> User:
    _require_building(db, user, building_id)
    if other_id == user.id or other_id not in access.building_user_ids(db, building_id):
        raise _not_found()
    return db.get(User, other_id)


def _require_building(db: DbSession, user: User, building_id: uuid.UUID) -> None:
    if not access.in_building(db, user, building_id):
        raise ApiError(404, ErrorCode.NOT_FOUND, "Building not found")


def _state_of(db: DbSession, user: User, conversation_id: uuid.UUID) -> ConversationState | None:
    return db.scalar(
        select(ConversationState).where(
            ConversationState.conversation_id == conversation_id, ConversationState.user_id == user.id
        )
    )


def _ensure_state(db: DbSession, user: User, conversation_id: uuid.UUID) -> ConversationState:
    state = _state_of(db, user, conversation_id)
    if state is None:
        state = ConversationState(conversation_id=conversation_id, user_id=user.id, manual_unread=False)
        db.add(state)
        db.flush()
    return state


def _blocked_between(db: DbSession, a: uuid.UUID, b: uuid.UUID) -> bool:
    return bool(
        db.scalar(
            select(UserBlock.id).where(
                or_(
                    (UserBlock.blocker_id == a) & (UserBlock.blocked_id == b),
                    (UserBlock.blocker_id == b) & (UserBlock.blocked_id == a),
                )
            )
        )
    )


def _names(db: DbSession, user_ids) -> dict[uuid.UUID, str]:
    ids = [i for i in user_ids if i]
    if not ids:
        return {}
    return dict(db.execute(select(User.id, User.full_name).where(User.id.in_(ids))).all())


def _sender(message: Message, names: dict[uuid.UUID, str]) -> str:
    return names.get(message.sender_id, DELETED_USER) if message.sender_id else DELETED_USER


def _attachment_out(attachment: ChatAttachment) -> AttachmentOut:
    return AttachmentOut(
        id=attachment.id,
        kind=attachment.kind,
        filename=attachment.filename,
        content_type=attachment.content_type,
        size=attachment.size,
        created_at=_utc(attachment.created_at),
    )


def _event(conv: Conversation) -> dict:
    return {"type": "chat", "buildingId": str(conv.building_id), "conversationId": str(conv.id)}


def _direct_key(building_id: uuid.UUID, a: uuid.UUID, b: uuid.UUID) -> str:
    first, second = sorted([str(a), str(b)])
    return f"{building_id}:{first}:{second}"


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC)


def _invalid(field: str, message: str) -> ApiError:
    return ApiError(400, ErrorCode.VALIDATION_FAILED, "Invalid chat request", {field: message})


def _not_found() -> ApiError:
    return ApiError(404, ErrorCode.NOT_FOUND, "Not found")
