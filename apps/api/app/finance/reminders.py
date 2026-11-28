"""„Напомни“: the manager reminds the people of a unit that its fees are unpaid.

The reminder is an ordinary notification (the bell in the app), sent to the unit's owners and
residents who have an account. One reminder per unit per day: enough to be useful, and it cannot
turn into pressure on a neighbour. The time of the last reminder is shown next to the unit.
"""

import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings import access
from app.buildings.models import Entrance, Unit
from app.db import utcnow
from app.errors import ApiError, ErrorCode
from app.finance.labels import unit_label
from app.notifications import service as notifications
from app.notifications.models import Notification

ONCE_PER = timedelta(days=1)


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
    people = notifications.unit_payer_ids(db, unit.id)
    if not people:
        raise ApiError(
            400, ErrorCode.VALIDATION_FAILED, "Nobody to remind", {"_": "Никой от обекта няма профил"}
        )
    notifications.notify(
        db,
        people,
        entrance.building_id,
        notifications.Kind.FEE_REMINDER,
        {
            "unitId": str(unit.id),
            "unitLabel": unit_label(unit, entrance),
            "dueCents": due,
            "managerName": user.full_name,
        },
    )
    db.commit()
    return utcnow()
