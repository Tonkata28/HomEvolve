""" "История на промените": one row per change in the registers (author, time, what, why).

`record` only adds the row to the session; the caller commits it together with the change
itself, so there is an entry exactly when the change happened (the same rule as notifications).
Only managers of the building read the history. Nothing can change or delete an entry.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings import access
from app.buildings.models import Building, ChangeAction, ChangeLog, Condominium, Entrance, Unit
from app.buildings.schemas import ChangeOut, HistoryOut
from app.errors import ApiError, ErrorCode

PAGE = 200  # the newest entries; enough for one building for a long time


def record(
    db: DbSession,
    building_id: uuid.UUID,
    actor: User,
    action: ChangeAction,
    subject: str,
    reason: str | None = None,
) -> None:
    db.add(
        ChangeLog(
            building_id=building_id,
            actor_id=actor.id,
            actor_name=actor.full_name,
            action=action.value,
            subject=subject,
            reason=(reason or "").strip() or None,
        )
    )


def unit_subject(unit: Unit) -> str:
    return f"Ап. {unit.number} · Вход {unit.entrance.name}"


def entrances_subject(db: DbSession, condominium_id: uuid.UUID) -> str:
    names = db.scalars(
        select(Entrance.name)
        .where(Entrance.condominium_id == condominium_id)
        .order_by(Entrance.sort_order, Entrance.name)
    ).all()
    return "Вход " + ", ".join(names) if names else "Сградата"


def history(db: DbSession, user: User, building_id: uuid.UUID) -> HistoryOut:
    building = db.get(Building, building_id)
    if building is None or not access.in_building(db, user, building_id):
        raise ApiError(404, ErrorCode.NOT_FOUND, "Not found")
    condominiums = db.scalars(select(Condominium.id).where(Condominium.building_id == building_id))
    # The controller has access to all the documentation (ЗУЕС чл. 24, ал. 4).
    if not any(
        access.is_manager(db, user, cid) or access.is_controller(db, user, cid) for cid in condominiums
    ):
        raise ApiError(403, ErrorCode.FORBIDDEN, "Only the manager or the controller")
    rows = db.scalars(
        select(ChangeLog)
        .where(ChangeLog.building_id == building_id)
        .order_by(ChangeLog.created_at.desc(), ChangeLog.id)
        .limit(PAGE)
    ).all()
    return HistoryOut(
        changes=[
            ChangeOut(
                id=r.id,
                action=r.action,
                subject=r.subject,
                author=r.actor_name,
                reason=r.reason,
                at=r.created_at,
            )
            for r in rows
        ]
    )
