"""Reminders that the fees of a unit are unpaid: the manager's „Напомни“, and automatic ones.

A reminder is an ordinary notification (the bell, push, and e-mail: notifications/email.py), sent
to the unit's owners and residents who have an account. One reminder per unit per day: enough to be
useful, and it cannot turn into pressure on a neighbour. The time of the last reminder is shown
next to the unit.

Automatic reminders need no setting: the server reminds a unit when a fee is still unpaid 5 days
after its due date, and again every 7 days while anything stays unpaid. A reminder by hand counts
too: the next automatic one waits the full interval after it. They go out only in the daytime, Bulgarian time.
"""

import uuid
from datetime import UTC as UTC_ZONE
from datetime import date, datetime, timedelta

from sqlalchemy import select, text
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings import access
from app.buildings.models import Building, Condominium, Entrance, Unit
from app.db import SOFIA, local_today, utcnow
from app.errors import ApiError, ErrorCode
from app.finance.labels import unit_label
from app.finance.models import Charge
from app.finance.payments import paid_by_charge
from app.notifications import service as notifications
from app.notifications.models import Notification

ONCE_PER = timedelta(days=1)
# Automatic reminders: the first this many days after the due date, then again every so many days.
AFTER_DAYS = 5
EVERY = timedelta(days=7)
# They go out between 10:00 and 20:00 in Bulgaria, never at night.
DAY_HOURS = range(10, 20)


def last_reminders(db: DbSession, unit_ids: list[uuid.UUID]) -> dict[uuid.UUID, datetime]:
    """When each unit was last reminded (any person of the unit got it), for the unpaid list."""
    if not unit_ids:
        return {}
    wanted = {str(u) for u in unit_ids}
    latest: dict[uuid.UUID, datetime] = {}
    for params, created in db.execute(
        select(Notification.params, Notification.created_at).where(
            Notification.kind == notifications.Kind.FEE_REMINDER.value,
            Notification.created_at > utcnow() - timedelta(days=60),
        )
    ):
        unit = params.get("unitId")
        if unit in wanted:
            key = uuid.UUID(unit)
            latest[key] = max(latest.get(key, created), created)
    return latest


def remind(db: DbSession, user: User, unit_id: uuid.UUID) -> datetime:
    """„Напомни“ by hand, from the unpaid list."""
    from app.finance.reports import unit_debt  # reports imports this module for the list

    unit = db.get(Unit, unit_id)
    if unit is None:
        raise ApiError(404, ErrorCode.NOT_FOUND, "Not found")
    entrance = db.get(Entrance, unit.entrance_id)
    if not access.is_manager(db, user, entrance.condominium_id):
        raise ApiError(404, ErrorCode.NOT_FOUND, "Not found")
    due = unit_debt(db, unit.id)
    if due <= 0:
        raise ApiError(
            400, ErrorCode.VALIDATION_FAILED, "Nothing is due", {"_": "Обектът няма просрочени такси"}
        )
    last = last_reminders(db, [unit.id]).get(unit.id)
    if last and last > utcnow() - ONCE_PER:
        raise ApiError(429, ErrorCode.RATE_LIMITED, "Already reminded", {"_": "Днес вече е напомнено"})
    if not _send(db, unit, entrance, due, manager_name=user.full_name):
        raise ApiError(
            400, ErrorCode.VALIDATION_FAILED, "Nobody to remind", {"_": "Никой от обекта няма профил"}
        )
    db.commit()
    return utcnow()


def _send(db: DbSession, unit: Unit, entrance: Entrance, due: int, *, manager_name: str | None) -> bool:
    """One reminder to the people of a unit; False when none of them has an account."""
    people = notifications.unit_payer_ids(db, unit.id)
    if not people:
        return False
    params: dict = {"unitId": str(unit.id), "unitLabel": unit_label(unit, entrance), "dueCents": due}
    if manager_name is None:
        params["automatic"] = True
    else:
        params["managerName"] = manager_name
    notifications.notify(db, people, entrance.building_id, notifications.Kind.FEE_REMINDER, params)
    return True


# ── automatic reminders (run by notifications/reminders.py every minute) ──


def automatic(db: DbSession, now: datetime | None = None) -> int:
    """Reminds every unit that is due a reminder now; returns how many were reminded."""
    now = now or utcnow()
    local_hour = now.replace(tzinfo=UTC_ZONE).astimezone(SOFIA).hour
    if local_hour not in DAY_HOURS:
        return 0
    # Coordinates workers/dynos and releases automatically on commit/rollback.
    if not db.scalar(text("SELECT pg_try_advisory_xact_lock(80451293)")):
        db.rollback()
        return 0
    today = local_today()
    sent = 0
    condominiums = db.scalars(
        select(Condominium)
        .join(Building, Building.id == Condominium.building_id)
        .where(Building.deleted_at.is_(None))
    ).all()
    for condominium in condominiums:
        charges = db.scalars(
            select(Charge).where(Charge.condominium_id == condominium.id, Charge.due_date < today)
        ).all()
        paid = paid_by_charge(db, [c.id for c in charges])
        due: dict[uuid.UUID, int] = {}
        oldest: dict[uuid.UUID, date] = {}
        for charge in charges:
            left = charge.amount_cents - paid.get(charge.id, 0)
            if left > 0:
                due[charge.unit_id] = due.get(charge.unit_id, 0) + left
                oldest[charge.unit_id] = min(oldest.get(charge.unit_id, charge.due_date), charge.due_date)
        late_enough = [unit_id for unit_id in due if (today - oldest[unit_id]).days >= AFTER_DAYS]
        last = last_reminders(db, late_enough)
        for unit_id in late_enough:
            if unit_id in last and last[unit_id] > now - EVERY:
                continue
            unit = db.get(Unit, unit_id)
            entrance = db.get(Entrance, unit.entrance_id)
            if _send(db, unit, entrance, due[unit_id], manager_name=None):
                sent += 1
    db.commit()
    return sent
