"""Registers of the manager ("Хора", "Устройства и достъп") and the building's support contacts.

Who sees what:
- people and devices: only a manager, and only for the entrances of the condominiums they manage
  (the same rule as the register of units in units.py);
- support contacts: everybody in the building reads them, any manager of the building edits them.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.access import device_link
from app.access.models import AccessDevice
from app.auth.models import User
from app.buildings import access, history
from app.buildings.models import (
    Building,
    ChangeAction,
    Condominium,
    Entrance,
    MemberRole,
    Membership,
    Occupancy,
    Ownership,
    Person,
    SupportContact,
    Unit,
)
from app.buildings.schemas import (
    BuildingPeopleOut,
    BuildingPersonOut,
    DeviceOut,
    DevicesOut,
    SupportContactIn,
    SupportContactOut,
    SupportContactsOut,
)
from app.errors import ApiError, ErrorCode

# The order of the list: owners first, then the household, then tenants.
_RELATION_ORDER = {"OWNER": 0, "RESIDENT": 1, "TENANT": 2}


def people(db: DbSession, user: User, building_id: uuid.UUID) -> BuildingPeopleOut:
    """Everyone linked to a unit I manage today, from the house book and with accounts."""
    managed = _managed_or_403(db, user, building_id)
    rows: list[BuildingPersonOut] = []
    for table in (Ownership, Occupancy):
        query = (
            select(Person, table, Unit, Entrance.name)
            .join(table, table.person_id == Person.id)
            .join(Unit, Unit.id == table.unit_id)
            .join(Entrance, Entrance.id == Unit.entrance_id)
            .where(Entrance.condominium_id.in_(managed), table.ended_at.is_(None))
        )
        for person, link, unit, entrance in db.execute(query):
            rows.append(
                BuildingPersonOut(
                    name=person.full_name,
                    user_id=person.user_id,
                    relation="OWNER" if isinstance(link, Ownership) else link.kind.value,
                    unit_id=unit.id,
                    unit=unit.number,
                    entrance=entrance,
                )
            )
    rows.sort(key=lambda r: (r.name.casefold(), r.entrance, r.unit, _RELATION_ORDER[r.relation]))
    return BuildingPeopleOut(people=rows)


def devices(db: DbSession, user: User, building_id: uuid.UUID) -> DevicesOut:
    """The controllers on the entrances I manage: online or not, and how many people may open."""
    managed = _managed_or_403(db, user, building_id)
    entrances = db.scalars(
        select(Entrance)
        .where(Entrance.condominium_id.in_(managed))
        .order_by(Entrance.sort_order, Entrance.name)
    ).all()
    found = {
        d.entrance_id: d
        for d in db.scalars(
            select(AccessDevice).where(
                AccessDevice.entrance_id.in_([e.id for e in entrances]), AccessDevice.revoked_at.is_(None)
            )
        )
    }
    return DevicesOut(
        devices=[
            DeviceOut(
                id=found[e.id].id,
                name=found[e.id].name,
                entrance=e.name,
                online=device_link.links.is_online(found[e.id].id),
                allowed=_allowed(db, e),
            )
            for e in entrances
            if e.id in found
        ],
        entrances_without_device=[e.name for e in entrances if e.id not in found],
    )


def support_contacts(db: DbSession, user: User, building_id: uuid.UUID) -> SupportContactsOut:
    _building(db, user, building_id)
    contacts = db.scalars(
        select(SupportContact)
        .where(SupportContact.building_id == building_id)
        .order_by(SupportContact.category, SupportContact.created_at)
    ).all()
    return SupportContactsOut(
        contacts=[_contact_out(c) for c in contacts],
        can_edit=bool(_managed(db, user, building_id)),
    )


def add_support_contact(
    db: DbSession, user: User, building_id: uuid.UUID, body: SupportContactIn
) -> SupportContactOut:
    _managed_or_403(db, user, building_id)
    contact = SupportContact(building_id=building_id, created_by_id=user.id)
    _fill(contact, body)
    db.add(contact)
    history.record(db, building_id, user, ChangeAction.CONTACT_ADDED, contact.name, body.reason)
    db.commit()
    return _contact_out(contact)


def edit_support_contact(
    db: DbSession, user: User, contact_id: uuid.UUID, body: SupportContactIn
) -> SupportContactOut:
    contact = _editable(db, user, contact_id)
    _fill(contact, body)
    history.record(db, contact.building_id, user, ChangeAction.CONTACT_CHANGED, contact.name, body.reason)
    db.commit()
    return _contact_out(contact)


def delete_support_contact(
    db: DbSession, user: User, contact_id: uuid.UUID, reason: str | None = None
) -> None:
    contact = _editable(db, user, contact_id)
    history.record(db, contact.building_id, user, ChangeAction.CONTACT_REMOVED, contact.name, reason)
    db.delete(contact)
    db.commit()


# ── helpers ──


def _allowed(db: DbSession, entrance: Entrance) -> int:
    """People with an account who may open the entrance: its owners, residents and managers.

    The same rule the unlock button uses (access/service.py), counted per person.
    """
    linked = set()
    for table in (Ownership, Occupancy):
        linked.update(
            db.scalars(
                select(Person.user_id)
                .join(table, table.person_id == Person.id)
                .join(Unit, Unit.id == table.unit_id)
                .where(Unit.entrance_id == entrance.id, table.ended_at.is_(None), Person.user_id.is_not(None))
            )
        )
    linked.update(
        db.scalars(
            select(Person.user_id)
            .join(Membership, Membership.person_id == Person.id)
            .where(
                Membership.condominium_id == entrance.condominium_id,
                Membership.role == MemberRole.MANAGER,
                Membership.ended_at.is_(None),
                Person.user_id.is_not(None),
            )
        )
    )
    return len(linked)


def _managed(db: DbSession, user: User, building_id: uuid.UUID) -> set[uuid.UUID]:
    return {
        c.id
        for c in db.scalars(select(Condominium).where(Condominium.building_id == building_id))
        if access.is_manager(db, user, c.id)
    }


def _managed_or_403(db: DbSession, user: User, building_id: uuid.UUID) -> set[uuid.UUID]:
    _building(db, user, building_id)
    managed = _managed(db, user, building_id)
    if not managed:
        raise ApiError(403, ErrorCode.FORBIDDEN, "Only the manager")
    return managed


def _building(db: DbSession, user: User, building_id: uuid.UUID) -> Building:
    building = db.get(Building, building_id)
    if building is None or building.deleted_at is not None or not access.in_building(db, user, building_id):
        raise ApiError(404, ErrorCode.NOT_FOUND, "Not found")
    return building


def _editable(db: DbSession, user: User, contact_id: uuid.UUID) -> SupportContact:
    contact = db.get(SupportContact, contact_id)
    if contact is None or not access.in_building(db, user, contact.building_id):
        raise ApiError(404, ErrorCode.NOT_FOUND, "Not found")
    if not _managed(db, user, contact.building_id):
        raise ApiError(403, ErrorCode.FORBIDDEN, "Only the manager")
    return contact


def _fill(contact: SupportContact, body: SupportContactIn) -> None:
    contact.category = body.category
    contact.name = body.name.strip()
    contact.note = body.note.strip()
    contact.phone = body.phone


def _contact_out(c: SupportContact) -> SupportContactOut:
    return SupportContactOut(id=c.id, category=c.category, name=c.name, note=c.note, phone=c.phone)
