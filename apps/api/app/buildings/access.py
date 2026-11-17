"""Who may do what in a building.

Rights are not a label on the account: they come from what the person currently is
in that particular building (manager of a condominium, owner of a unit). They are read
from the database on every request, so taking a role away works immediately.
"""

import uuid

from sqlalchemy import exists, select
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings.models import (
    JoinRequest,
    JoinRole,
    MemberRole,
    Membership,
    Occupancy,
    Ownership,
    Person,
)


def person_for(db: DbSession, user: User) -> Person:
    """The person record of an account, created the first time it is needed."""
    person = db.scalar(select(Person).where(Person.user_id == user.id))
    if person is None:
        person = Person(user_id=user.id, full_name=user.full_name)
        db.add(person)
        db.flush()
    return person


def is_manager(db: DbSession, user: User, condominium_id: uuid.UUID) -> bool:
    return bool(
        db.scalar(
            select(
                exists().where(
                    Membership.condominium_id == condominium_id,
                    Membership.role == MemberRole.MANAGER,
                    Membership.ended_at.is_(None),
                    Membership.person_id == Person.id,
                    Person.user_id == user.id,
                )
            )
        )
    )


def owns_unit(db: DbSession, user: User, unit_id: uuid.UUID) -> bool:
    return bool(
        db.scalar(
            select(
                exists().where(
                    Ownership.unit_id == unit_id,
                    Ownership.ended_at.is_(None),
                    Ownership.person_id == Person.id,
                    Person.user_id == user.id,
                )
            )
        )
    )


def lives_in(db: DbSession, user: User, unit_id: uuid.UUID) -> bool:
    """A tenant or a family member of the unit (not its owner)."""
    return bool(
        db.scalar(
            select(
                exists().where(
                    Occupancy.unit_id == unit_id,
                    Occupancy.ended_at.is_(None),
                    Occupancy.person_id == Person.id,
                    Person.user_id == user.id,
                )
            )
        )
    )


def can_pay(db: DbSession, user: User, unit_id: uuid.UUID) -> bool:
    """Sees and pays the fees of a unit: its owner or someone who lives there."""
    return owns_unit(db, user, unit_id) or lives_in(db, user, unit_id)


def unit_has_registered_owner(db: DbSession, unit_id: uuid.UUID) -> bool:
    return bool(
        db.scalar(
            select(
                exists().where(
                    Ownership.unit_id == unit_id,
                    Ownership.ended_at.is_(None),
                    Ownership.person_id == Person.id,
                    Person.user_id.is_not(None),
                )
            )
        )
    )


def can_decide(db: DbSession, user: User, request: JoinRequest) -> bool:
    """An owner is let in by the manager. A tenant is let in by the unit's owner;
    if the owner has no account, the manager decides instead."""
    if request.role == JoinRole.OWNER:
        return is_manager(db, user, request.condominium_id)
    if unit_has_registered_owner(db, request.unit_id):
        return owns_unit(db, user, request.unit_id)
    return is_manager(db, user, request.condominium_id)
