"""Who may do what in a building.

Rights are not a label on the account: they come from what the person currently is
in that particular building (manager of a condominium, owner of a unit). They are read
from the database on every request, so taking a role away works immediately.
"""

import uuid
from collections.abc import Collection

from sqlalchemy import exists, or_, select
from sqlalchemy.orm import Session as DbSession
from sqlalchemy.orm import aliased

from app.auth.models import User
from app.buildings.models import (
    Condominium,
    Entrance,
    JoinRequest,
    JoinRole,
    MemberRole,
    Membership,
    Occupancy,
    Ownership,
    Person,
    Unit,
)


def person_for(db: DbSession, user: User) -> Person:
    """The person record of an account, created the first time it is needed."""
    person = db.scalar(select(Person).where(Person.user_id == user.id))
    if person is None:
        person = Person(user_id=user.id, full_name=user.full_name)
        db.add(person)
        db.flush()
    return person


def acting_as(user: User):
    """The people an account acts as: itself, and the companies it represents (ЗУЕС чл. 14, ал. 2)."""
    mine = select(Person.id).where(Person.user_id == user.id)
    return select(Person.id).where(or_(Person.user_id == user.id, Person.representative_id.in_(mine)))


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
                    Ownership.person_id.in_(acting_as(user)),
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
    if the owner has no account, the manager decides instead.

    Nobody decides their own request, not even a manager: otherwise anyone who manages an
    entrance could make themselves the owner of any apartment in it.
    """
    if request.user_id == user.id:
        return False
    if request.role == JoinRole.OWNER:
        return is_manager(db, user, request.condominium_id)
    if unit_has_registered_owner(db, request.unit_id):
        return owns_unit(db, user, request.unit_id)
    return is_manager(db, user, request.condominium_id)


def is_controller(db: DbSession, user: User, condominium_id: uuid.UUID) -> bool:
    """The owner chosen to check the manager's expenses without a document (FIN10)."""
    return bool(
        db.scalar(
            select(
                exists().where(
                    Membership.condominium_id == condominium_id,
                    Membership.role == MemberRole.CONTROLLER,
                    Membership.ended_at.is_(None),
                    Membership.person_id == Person.id,
                    Person.user_id == user.id,
                )
            )
        )
    )


def owns_in(db: DbSession, user: User, condominium_id: uuid.UUID) -> bool:
    """Owns at least one unit in the condominium."""
    return _linked_in(db, user, condominium_id, Ownership)


def is_member(db: DbSession, user: User, condominium_id: uuid.UUID) -> bool:
    """Anyone who belongs to the condominium: manager, controller, owner or resident."""
    return (
        is_manager(db, user, condominium_id)
        or is_controller(db, user, condominium_id)
        or _linked_in(db, user, condominium_id, Ownership)
        or _linked_in(db, user, condominium_id, Occupancy)
    )


def my_condominiums(db: DbSession, user: User, building_ids: Collection[uuid.UUID]) -> set[uuid.UUID]:
    """The condominiums of these buildings where is_member() is true, read with one query."""
    in_role = exists().where(
        Membership.condominium_id == Condominium.id,
        Membership.role.in_([MemberRole.MANAGER, MemberRole.CONTROLLER]),
        Membership.ended_at.is_(None),
        Membership.person_id == Person.id,
        Person.user_id == user.id,
    )
    in_unit = (
        exists().where(
            table.unit_id == Unit.id,
            Unit.entrance_id == Entrance.id,
            Entrance.condominium_id == Condominium.id,
            table.ended_at.is_(None),
            table.person_id.in_(acting_as(user)),
        )
        for table in (Ownership, Occupancy)
    )
    return set(
        db.scalars(
            select(Condominium.id).where(Condominium.building_id.in_(building_ids), or_(in_role, *in_unit))
        )
    )


def _linked_in(
    db: DbSession, user: User, condominium_id: uuid.UUID, table: type[Ownership] | type[Occupancy]
) -> bool:
    return bool(
        db.scalar(
            select(
                exists().where(
                    table.unit_id == Unit.id,
                    Unit.entrance_id == Entrance.id,
                    Entrance.condominium_id == condominium_id,
                    table.ended_at.is_(None),
                    table.person_id.in_(acting_as(user)),
                )
            )
        )
    )


def building_user_ids(db: DbSession, building_id: uuid.UUID) -> set[uuid.UUID]:
    """Every account that currently belongs to the building: owners, residents, managers, controllers.

    The building chat and the contact list follow this, so a person who leaves loses access at once.
    """
    in_units = (
        select(Person.user_id)
        .join(table, table.person_id == Person.id)
        .join(Unit, Unit.id == table.unit_id)
        .join(Entrance, Entrance.id == Unit.entrance_id)
        .where(Entrance.building_id == building_id, table.ended_at.is_(None), Person.user_id.is_not(None))
        for table in (Ownership, Occupancy)
    )
    roles = (
        select(Person.user_id)
        .join(Membership, Membership.person_id == Person.id)
        .join(Condominium, Condominium.id == Membership.condominium_id)
        .where(
            Condominium.building_id == building_id, Membership.ended_at.is_(None), Person.user_id.is_not(None)
        )
    )
    # The representative of a company that owns a unit here (ЗУЕС чл. 14, ал. 2).
    company = aliased(Person)
    representatives = (
        select(Person.user_id)
        .join(company, company.representative_id == Person.id)
        .join(Ownership, Ownership.person_id == company.id)
        .join(Unit, Unit.id == Ownership.unit_id)
        .join(Entrance, Entrance.id == Unit.entrance_id)
        .where(Entrance.building_id == building_id, Ownership.ended_at.is_(None), Person.user_id.is_not(None))
    )
    ids: set[uuid.UUID] = set()
    for query in (*in_units, roles, representatives):
        ids.update(db.scalars(query))
    return ids


def in_building(db: DbSession, user: User, building_id: uuid.UUID) -> bool:
    return user.id in building_user_ids(db, building_id)


def same_name(a: str, b: str) -> bool:
    """Names from the house book and from the account, compared without case and extra spaces."""
    return " ".join(a.casefold().split()) == " ".join(b.casefold().split())


def house_book_owners(db: DbSession, unit_id: uuid.UUID) -> list[Person]:
    """Owners of the unit taken from the house book who have no account yet ("непотвърдени")."""
    return list(
        db.scalars(
            select(Person)
            .join(Ownership, Ownership.person_id == Person.id)
            .where(Ownership.unit_id == unit_id, Ownership.ended_at.is_(None), Person.user_id.is_(None))
            .order_by(Person.full_name)
        )
    )
