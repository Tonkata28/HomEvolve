"""Making notifications, and the bell's list.

Modules call `notify` in the same transaction as the event itself, so a notification exists
exactly when the event does. Each person's settings for the building decide what they get
(Профил → Известия); important ones, such as announcements and join requests, always arrive.
After the transaction commits, the open apps get a nudge over the real-time line, and each new
notification also goes out as a push message to the person's phones and browsers (app/push); the
important ones also by e-mail (notifications/email.py).
"""

import uuid
from collections.abc import Iterable
from enum import StrEnum

from sqlalchemy import event, func, select, update
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings.models import (
    Building,
    Condominium,
    Entrance,
    Membership,
    Occupancy,
    Ownership,
    Person,
    Unit,
)
from app.db import utcnow
from app.errors import ApiError, ErrorCode
from app.notifications import email
from app.notifications.models import Notification
from app.notifications.schemas import NotificationOut, NotificationsOut
from app.profile.models import NotificationPreference
from app.push import sender as push
from app.realtime import hub

LIST_LIMIT = 100


class Kind(StrEnum):
    CHAT_MESSAGE = "CHAT_MESSAGE"
    POLL = "POLL"
    POLL_DEADLINE = "POLL_DEADLINE"
    ISSUE_CREATED = "ISSUE_CREATED"
    FEE_CHARGED = "FEE_CHARGED"
    MEETING = "MEETING"
    MEETING_CANCELLED = "MEETING_CANCELLED"
    PROTOCOL = "PROTOCOL"
    ISSUE_STATUS = "ISSUE_STATUS"
    WITHDRAWAL_DECIDED = "WITHDRAWAL_DECIDED"
    JOIN_REQUEST = "JOIN_REQUEST"
    JOIN_DECIDED = "JOIN_DECIDED"
    ANNOUNCEMENT = "ANNOUNCEMENT"
    CASH_RECEIPT = "CASH_RECEIPT"
    PAYMENT = "PAYMENT"
    BUILDING_DELETED = "BUILDING_DELETED"
    HOUSE_BOOK_DUE = "HOUSE_BOOK_DUE"  # ЗУЕС чл. 7, ал. 3: 15 days to give the house book data
    FEE_REMINDER = "FEE_REMINDER"  # the manager's „Напомни“ about unpaid fees (finance/reminders.py)
    # Everything else that changes in a building reaches the people it concerns too.
    ISSUE_NOTE = "ISSUE_NOTE"  # the manager's „Последна актуализация“ on my signal
    ISSUE_CONFIRMED = "ISSUE_CONFIRMED"  # a neighbour: „И при мен е така“ on my signal
    WITHDRAWAL_REQUESTED = "WITHDRAWAL_REQUESTED"  # to the managers who decide it
    POLL_CLOSED = "POLL_CLOSED"  # closed by the manager or its deadline passed: the results
    MEETING_SOON = "MEETING_SOON"  # about an hour before it starts (notifications/reminders.py)
    MEETING_STARTED = "MEETING_STARTED"  # the organizer opened the video room
    EXPENSE_ADDED = "EXPENSE_ADDED"
    EXPENSE_DISPUTED = "EXPENSE_DISPUTED"  # to the managers and the controller
    EXPENSE_DECIDED = "EXPENSE_DECIDED"  # the controller's decision, to the managers
    CASH_CHECK = "CASH_CHECK"  # the controller counted the cash
    CONTROLLER_APPOINTED = "CONTROLLER_APPOINTED"  # to the new controller
    FEE_RULES_CHANGED = "FEE_RULES_CHANGED"
    DOCUMENT_ADDED = "DOCUMENT_ADDED"  # a new document in „Документи“
    OFFER_TOPIC = "OFFER_TOPIC"  # a new repair job collecting offers
    OFFER_ADDED = "OFFER_ADDED"
    OFFER_CHOSEN = "OFFER_CHOSEN"
    CHAT_GROUP_ADDED = "CHAT_GROUP_ADDED"  # someone made a group with me in it
    CHAT_MENTION = "CHAT_MENTION"  # someone tagged me with @ in a group or the building chat
    CHAT_REACTION = "CHAT_REACTION"  # someone reacted to my chat message


# The switch in the settings that turns a kind off; None means it cannot be turned off.
SETTING: dict[Kind, str | None] = {
    Kind.CHAT_MESSAGE: "chat",
    Kind.POLL: "polls",
    Kind.POLL_DEADLINE: "polls",
    Kind.ISSUE_CREATED: "issues",
    Kind.FEE_CHARGED: "finance",
    Kind.MEETING: "meetings",
    Kind.MEETING_CANCELLED: "meetings",
    Kind.PROTOCOL: "meetings",
    Kind.ISSUE_STATUS: "issues",
    Kind.WITHDRAWAL_DECIDED: "issues",
    Kind.CASH_RECEIPT: "finance",
    Kind.PAYMENT: "finance",
    Kind.JOIN_REQUEST: None,
    Kind.JOIN_DECIDED: None,
    Kind.ANNOUNCEMENT: None,
    Kind.BUILDING_DELETED: None,
    Kind.HOUSE_BOOK_DUE: None,
    # Not switchable: a debt to the building is not a newsletter, and it comes at most once a day.
    Kind.FEE_REMINDER: None,
    Kind.ISSUE_NOTE: "issues",
    Kind.ISSUE_CONFIRMED: "issues",
    # The manager must decide it, like a join request.
    Kind.WITHDRAWAL_REQUESTED: None,
    Kind.POLL_CLOSED: "polls",
    Kind.MEETING_SOON: "meetings",
    Kind.MEETING_STARTED: "meetings",
    Kind.EXPENSE_ADDED: "finance",
    # Addressed to the people who must act on it.
    Kind.EXPENSE_DISPUTED: None,
    Kind.EXPENSE_DECIDED: "finance",
    Kind.CASH_CHECK: "finance",
    Kind.CONTROLLER_APPOINTED: None,
    Kind.FEE_RULES_CHANGED: "finance",
    Kind.DOCUMENT_ADDED: None,
    Kind.OFFER_TOPIC: None,
    Kind.OFFER_ADDED: None,
    Kind.OFFER_CHOSEN: None,
    Kind.CHAT_GROUP_ADDED: "chat",
    Kind.CHAT_MENTION: "chat",
    Kind.CHAT_REACTION: "chat",
}


def notify(
    db: DbSession,
    user_ids: Iterable[uuid.UUID],
    building_id: uuid.UUID,
    kind: Kind,
    params: dict,
    *,
    skip: uuid.UUID | None = None,
) -> None:
    """Adds one notification per person (not `skip`, usually whoever caused it). The caller commits."""
    wanted = set(user_ids) - {skip}
    setting = SETTING[kind]
    if setting and wanted:
        off = {
            pref.user_id
            for pref in db.scalars(
                select(NotificationPreference).where(
                    NotificationPreference.building_id == building_id,
                    NotificationPreference.user_id.in_(wanted),
                )
            )
            if pref.settings.get(setting) is False
        }
        wanted -= off
    created: set[uuid.UUID] = set()
    for user_id in wanted:
        # The id is set here, so the push after commit knows which rows to send.
        notification_id = uuid.uuid4()
        created.add(notification_id)
        db.add(
            Notification(
                id=notification_id, user_id=user_id, building_id=building_id, kind=kind.value, params=params
            )
        )
    _nudge_after_commit(db, wanted, created)


def condominium_user_ids(db: DbSession, condominium_id: uuid.UUID) -> set[uuid.UUID]:
    """Everyone with an account in a condominium: owners, residents and its roles."""
    ids: set[uuid.UUID] = set()
    for table in (Ownership, Occupancy):
        ids.update(
            db.scalars(
                select(Person.user_id)
                .join(table, table.person_id == Person.id)
                .join(Unit, Unit.id == table.unit_id)
                .join(Entrance, Entrance.id == Unit.entrance_id)
                .where(
                    Entrance.condominium_id == condominium_id,
                    table.ended_at.is_(None),
                    Person.user_id.is_not(None),
                )
            )
        )
    ids.update(
        db.scalars(
            select(Person.user_id)
            .join(Membership, Membership.person_id == Person.id)
            .where(
                Membership.condominium_id == condominium_id,
                Membership.ended_at.is_(None),
                Person.user_id.is_not(None),
            )
        )
    )
    return ids


def unit_payer_ids(db: DbSession, unit_id: uuid.UUID) -> set[uuid.UUID]:
    """Those who see and pay the fees of a unit: its owners and the people living there."""
    ids: set[uuid.UUID] = set()
    for table in (Ownership, Occupancy):
        ids.update(
            db.scalars(
                select(Person.user_id)
                .join(table, table.person_id == Person.id)
                .where(table.unit_id == unit_id, table.ended_at.is_(None), Person.user_id.is_not(None))
            )
        )
    return ids


def managers_of(db: DbSession, condominium_id: uuid.UUID) -> set[uuid.UUID]:
    """The accounts that manage a condominium."""
    from app.buildings import access

    users = db.scalars(select(User).where(User.id.in_(condominium_user_ids(db, condominium_id))))
    return {u.id for u in users if access.is_manager(db, u, condominium_id)}


def controllers_of(db: DbSession, condominium_id: uuid.UUID) -> set[uuid.UUID]:
    """The account of the condominium's controller (контрольор), if one is chosen and registered."""
    from app.buildings import access

    users = db.scalars(select(User).where(User.id.in_(condominium_user_ids(db, condominium_id))))
    return {u.id for u in users if access.is_controller(db, u, condominium_id)}


def building_of(db: DbSession, condominium_id: uuid.UUID) -> uuid.UUID:
    condominium = db.get(Condominium, condominium_id)
    assert condominium is not None  # noqa: S101  (callers pass an existing condominium)
    return condominium.building_id


# ── the bell ──


def my_notifications(db: DbSession, user: User) -> NotificationsOut:
    rows = db.execute(
        select(Notification, Building.name)
        .join(Building, Building.id == Notification.building_id)
        .where(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc())
        .limit(LIST_LIMIT)
    ).all()
    unread = db.scalar(
        select(func.count()).where(Notification.user_id == user.id, Notification.read_at.is_(None))
    )
    return NotificationsOut(
        items=[
            NotificationOut(
                id=n.id,
                building_id=n.building_id,
                building_name=name,
                kind=n.kind,
                params=n.params,
                created_at=n.created_at,
                read=n.read_at is not None,
            )
            for n, name in rows
        ],
        unread=unread or 0,
    )


def mark_read(db: DbSession, user: User, notification_id: uuid.UUID) -> None:
    found = db.get(Notification, notification_id)
    if found is None or found.user_id != user.id:
        raise ApiError(404, ErrorCode.NOT_FOUND, "Not found")
    if found.read_at is None:
        found.read_at = utcnow()
        db.commit()


def mark_all_read(db: DbSession, user: User) -> None:
    db.execute(
        update(Notification)
        .where(Notification.user_id == user.id, Notification.read_at.is_(None))
        .values(read_at=utcnow())
    )
    db.commit()


# The notifications that carry one chat message: deleted, edited and read together with it.
CHAT_MESSAGE_KINDS = (Kind.CHAT_MESSAGE.value, Kind.CHAT_MENTION.value, Kind.CHAT_REACTION.value)


def reaction_notice(db: DbSession, message_id: uuid.UUID, by_id: uuid.UUID) -> Notification | None:
    """The author's notification about one person's reaction to one message, if there is one."""
    return db.scalar(
        select(Notification).where(
            Notification.kind == Kind.CHAT_REACTION.value,
            Notification.params["messageId"].astext == str(message_id),
            Notification.params["byId"].astext == str(by_id),
        )
    )


def forget(db: DbSession, notice: Notification) -> None:
    """Removes one notification (what it told is no longer true). The caller commits."""
    db.delete(notice)
    _nudge_after_commit(db, {notice.user_id}, set())


def update_params(db: DbSession, notice: Notification, changes: dict) -> None:
    """Changes what one notification says, without a new push. The caller commits."""
    notice.params = {**notice.params, **changes}
    _nudge_after_commit(db, {notice.user_id}, set())


def _chat_notices(db: DbSession, message_id: uuid.UUID) -> list[Notification]:
    return list(
        db.scalars(
            select(Notification).where(
                Notification.kind.in_(CHAT_MESSAGE_KINDS),
                Notification.params["messageId"].astext == str(message_id),
            )
        )
    )


def forget_chat_message(db: DbSession, message_id: uuid.UUID) -> None:
    """A deleted or hidden chat message leaves the bell too: its text must not stay readable there.

    A push already shown on a phone cannot be taken back. The caller commits.
    """
    notices = _chat_notices(db, message_id)
    for notice in notices:
        db.delete(notice)
    _nudge_after_commit(db, {n.user_id for n in notices}, set())


def edit_chat_message(db: DbSession, message_id: uuid.UUID, text: str) -> None:
    """An edited chat message shows its new text in the bell. The caller commits."""
    notices = _chat_notices(db, message_id)
    for notice in notices:
        notice.params = {**notice.params, "text": text[:160]}
    _nudge_after_commit(db, {n.user_id for n in notices}, set())


def mark_chat_read(db: DbSession, user_id: uuid.UUID, conversation_id: uuid.UUID) -> None:
    """Reading a chat also reads its message notifications in the bell. The caller commits."""
    result = db.execute(
        update(Notification)
        .where(
            Notification.user_id == user_id,
            Notification.kind.in_(CHAT_MESSAGE_KINDS),
            Notification.params["conversationId"].astext == str(conversation_id),
            Notification.read_at.is_(None),
        )
        .values(read_at=utcnow())
        .execution_options(synchronize_session=False)
    )
    if result.rowcount:
        # The bell on this person's other screens and devices drops the unread mark too.
        _nudge_after_commit(db, {user_id}, set())


def _nudge_after_commit(db: DbSession, user_ids: set[uuid.UUID], notification_ids: set[uuid.UUID]) -> None:
    """The open apps reload the bell, and push goes out, only once the notifications are really saved.

    A rolled-back notification is never sent: push looks the rows up again and finds nothing.
    """
    if not user_ids:
        return
    waiting: set[uuid.UUID] = db.info.setdefault("notify_users", set())
    pending: set[uuid.UUID] = db.info.setdefault("notify_push", set())
    if not waiting:

        def send(session: DbSession) -> None:
            users = session.info.pop("notify_users", set())
            created = session.info.pop("notify_push", set())
            if users:
                hub.publish(users, {"type": "notifications"})
            push.schedule(created)
            email.schedule(created)

        event.listen(db, "after_commit", send, once=True)
    waiting.update(user_ids)
    pending.update(notification_ids)
