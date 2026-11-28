"""Making notifications, and the bell's list.

Modules call `notify` in the same transaction as the event itself, so a notification exists
exactly when the event does. Each person's settings for the building decide what they get
(Профил → Известия); important ones, such as announcements and join requests, always arrive.
After the transaction commits, the open apps get a nudge over the real-time line.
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
from app.notifications.models import Notification
from app.notifications.schemas import NotificationOut, NotificationsOut
from app.profile.models import NotificationPreference
from app.realtime import hub

LIST_LIMIT = 100


class Kind(StrEnum):
    POLL = "POLL"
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


# The switch in the settings that turns a kind off; None means it cannot be turned off.
SETTING: dict[Kind, str | None] = {
    Kind.POLL: "polls",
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
    for user_id in wanted:
        db.add(Notification(user_id=user_id, building_id=building_id, kind=kind.value, params=params))
    _nudge_after_commit(db, wanted)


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


def _nudge_after_commit(db: DbSession, user_ids: set[uuid.UUID]) -> None:
    """The open apps reload the bell only once the notifications are really saved."""
    if not user_ids:
        return
    waiting: set[uuid.UUID] = db.info.setdefault("notify_users", set())
    if not waiting:

        def send(session: DbSession) -> None:
            users = session.info.pop("notify_users", set())
            if users:
                hub.publish(users, {"type": "notifications"})

        event.listen(db, "after_commit", send, once=True)
    waiting.update(user_ids)
