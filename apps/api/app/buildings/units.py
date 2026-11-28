"""The "Сграда" section: my units, one unit with its people, the building, and the register.

Who sees whom:
- the people of one unit (owners, household, tenants) see each other, and its manager sees them;
- everybody in the building sees its structure and who manages it;
- only a manager sees the register of the units they manage, with the owners from the house book.
Names of people in other apartments are never shown to residents.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings import access, history
from app.buildings.models import (
    Building,
    ChangeAction,
    Condominium,
    Entrance,
    JoinRequest,
    MemberRole,
    Membership,
    Occupancy,
    OccupancyKind,
    Ownership,
    Person,
    RequestStatus,
    Unit,
)
from app.buildings.schemas import (
    AboutEntranceOut,
    AboutOut,
    ManagerOut,
    MyUnitOut,
    MyUnitsOut,
    PendingUnitOut,
    RegisterOut,
    RegisterUnitOut,
    UnitBookIn,
    UnitDetailOut,
    UnitPersonOut,
)
from app.errors import ApiError, ErrorCode


def my_units(db: DbSession, user: User, building_id: uuid.UUID) -> MyUnitsOut:
    building = _building(db, user, building_id)
    units: dict[uuid.UUID, MyUnitOut] = {}
    for table in (Ownership, Occupancy):
        rows = db.execute(
            select(Unit, table)
            .join(table, table.unit_id == Unit.id)
            .join(Person, Person.id == table.person_id)
            .join(Entrance, Entrance.id == Unit.entrance_id)
            .where(
                Entrance.building_id == building_id,
                Person.id.in_(access.acting_as(user)),
                table.ended_at.is_(None),
            )
        )
        for unit, link in rows:
            relation = "OWNER" if isinstance(link, Ownership) else link.kind.value
            # Owning beats living there when both are true.
            if unit.id not in units or relation == "OWNER":
                units[unit.id] = MyUnitOut(
                    id=unit.id,
                    number=unit.number,
                    floor=unit.floor,
                    purpose=unit.purpose,
                    area_m2=_num(unit.area_m2),
                    ideal_parts=_num(unit.ideal_parts),
                    entrance=unit.entrance.name,
                    relation=relation,
                )
    pending = db.scalars(
        select(JoinRequest)
        .join(Unit, Unit.id == JoinRequest.unit_id)
        .join(Entrance, Entrance.id == Unit.entrance_id)
        .where(
            JoinRequest.user_id == user.id,
            JoinRequest.status == RequestStatus.PENDING,
            Entrance.building_id == building_id,
        )
    ).all()
    return MyUnitsOut(
        units=sorted(units.values(), key=lambda u: (u.entrance, _number_key(u.number))),
        pending=[
            PendingUnitOut(
                request_id=r.id, number=r.unit.number, entrance=r.unit.entrance.name, role=r.role.value
            )
            for r in pending
        ],
        unit_count=sum(len(e.units) for e in building.entrances),
    )


def unit(db: DbSession, user: User, unit_id: uuid.UUID) -> UnitDetailOut:
    found = db.get(Unit, unit_id)
    if found is None:
        raise _not_found()
    mine = access.owns_unit(db, user, unit_id) or access.lives_in(db, user, unit_id)
    manager = access.is_manager(db, user, found.entrance.condominium_id)
    if not (mine or manager):
        raise _not_found()

    owners = db.execute(
        select(Person, Ownership)
        .join(Ownership, Ownership.person_id == Person.id)
        .where(Ownership.unit_id == unit_id, Ownership.ended_at.is_(None))
        .order_by(Ownership.started_at)
    ).all()
    occupants = db.execute(
        select(Person, Occupancy)
        .join(Occupancy, Occupancy.person_id == Person.id)
        .where(Occupancy.unit_id == unit_id, Occupancy.ended_at.is_(None))
        .order_by(Occupancy.started_at)
    ).all()

    def person(p: Person, since: datetime, lives_here: bool = True) -> UnitPersonOut:
        return UnitPersonOut(
            name=p.full_name,
            me=p.user_id == user.id,
            has_account=p.user_id is not None,
            since=since.date(),
            lives_here=lives_here,
        )

    return UnitDetailOut(
        id=found.id,
        number=found.number,
        floor=found.floor,
        purpose=found.purpose,
        area_m2=_num(found.area_m2),
        ideal_parts=_num(found.ideal_parts),
        entrance=found.entrance.name,
        owners=[person(p, o.started_at, o.lives_here) for p, o in owners],
        household=[person(p, o.started_at) for p, o in occupants if o.kind == OccupancyKind.RESIDENT],
        tenants=[person(p, o.started_at) for p, o in occupants if o.kind == OccupancyKind.TENANT],
        is_owner=access.owns_unit(db, user, unit_id),
        can_manage=manager,
        join_code=found.entrance.condominium.join_code
        if manager or access.owns_unit(db, user, unit_id)
        else None,
    )


def about(db: DbSession, user: User, building_id: uuid.UUID) -> AboutOut:
    building = _building(db, user, building_id)
    entrances = sorted(building.entrances, key=lambda e: (e.sort_order, e.name))
    managers = db.execute(
        select(Person.full_name, Person.user_id, Condominium.id)
        .join(Membership, Membership.person_id == Person.id)
        .join(Condominium, Condominium.id == Membership.condominium_id)
        .where(
            Condominium.building_id == building_id,
            Membership.role == MemberRole.MANAGER,
            Membership.ended_at.is_(None),
        )
        .order_by(Person.full_name)
    ).all()
    entrance_names = {
        c: [e.name for e in entrances if e.condominium_id == c] for c in {e.condominium_id for e in entrances}
    }
    whole = len(entrance_names) == 1
    floors = {u.floor for e in entrances for u in e.units}
    return AboutOut(
        photo_url=building.photo_url,
        can_manage=any(
            access.is_manager(db, user, cid)
            for cid in db.scalars(select(Condominium.id).where(Condominium.building_id == building_id))
        ),
        name=building.name,
        address=building.address,
        city=building.city,
        entrance_count=len(entrances),
        floor_count=len(floors),
        unit_count=sum(len(e.units) for e in entrances),
        entrances=[
            AboutEntranceOut(
                name=e.name,
                units=len(e.units),
                floors=len({u.floor for u in e.units}) if e.units else 0,
                area_m2=round(sum(float(u.area_m2 or 0) for u in e.units), 2),
                ideal_parts=round(sum(float(u.ideal_parts or 0) for u in e.units), 3),
            )
            for e in entrances
        ],
        managers=[
            ManagerOut(
                name=name, user_id=user_id, entrances=[] if whole else entrance_names.get(condo_id, [])
            )
            for name, user_id, condo_id in managers
        ],
    )


def register(db: DbSession, user: User, building_id: uuid.UUID) -> RegisterOut:
    """The units of the condominiums I manage or check, with their owners from the house book.

    The controller sees it too, without changing anything (ЗУЕС чл. 7, ал. 4 и чл. 24, ал. 4).
    """
    _building(db, user, building_id)
    condominiums = list(db.scalars(select(Condominium).where(Condominium.building_id == building_id)))
    managed = {c.id for c in condominiums if access.is_manager(db, user, c.id)}
    managed |= {c.id for c in condominiums if access.is_controller(db, user, c.id)}
    if not managed:
        raise ApiError(403, ErrorCode.FORBIDDEN, "Only the manager or the controller")
    units = db.scalars(
        select(Unit)
        .join(Entrance, Entrance.id == Unit.entrance_id)
        .where(Entrance.condominium_id.in_(managed))
        .order_by(Entrance.sort_order, Entrance.name, Unit.sort_order)
    ).all()
    owners: dict[uuid.UUID, list[Person]] = {}
    for unit_id, person in db.execute(
        select(Ownership.unit_id, Person)
        .join(Person, Person.id == Ownership.person_id)
        .where(Ownership.unit_id.in_([u.id for u in units]), Ownership.ended_at.is_(None))
        .order_by(Person.full_name)
    ):
        owners.setdefault(unit_id, []).append(person)
    return RegisterOut(
        units=[
            RegisterUnitOut(
                id=u.id,
                number=u.number,
                floor=u.floor,
                entrance=u.entrance.name,
                owners=[p.full_name for p in owners.get(u.id, [])],
                confirmed_owners=sum(1 for p in owners.get(u.id, []) if p.user_id is not None),
                needs_check=u.id not in owners,
                ideal_parts=_num(u.ideal_parts),
                condominium_id=u.entrance.condominium_id,
            )
            for u in units
        ],
        ideal_parts_totals=_ideal_totals(db, managed),
    )


def edit_book(db: DbSession, user: User, unit_id: uuid.UUID, data: UnitBookIn) -> UnitDetailOut:
    """The manager copies purpose, area and ideal parts from the book. Recorded in the history."""
    found = db.get(Unit, unit_id)
    if found is None or not access.in_building(db, user, found.entrance.building_id):
        raise _not_found()
    if not access.is_manager(db, user, found.entrance.condominium_id):
        raise ApiError(403, ErrorCode.FORBIDDEN, "Only the manager")
    found.purpose = data.purpose
    found.area_m2 = Decimal(str(data.area_m2)) if data.area_m2 is not None else None
    found.ideal_parts = Decimal(str(data.ideal_parts)) if data.ideal_parts is not None else None
    history.record(
        db,
        found.entrance.building_id,
        user,
        ChangeAction.UNIT_BOOK_CHANGED,
        history.unit_subject(found),
        data.reason,
    )
    db.commit()
    return unit(db, user, unit_id)


def _num(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


def _ideal_totals(db: DbSession, condominium_ids: set[uuid.UUID]) -> dict[str, float]:
    totals: dict[str, float] = {}
    for condominium_id in condominium_ids:
        units = db.scalars(
            select(Unit)
            .join(Entrance, Entrance.id == Unit.entrance_id)
            .where(Entrance.condominium_id == condominium_id)
        ).all()
        names = sorted({u.entrance.name for u in units})
        label = "Вход " + ", ".join(names) if names else ""
        totals[label] = round(sum(float(u.ideal_parts or 0) for u in units), 3)
    return totals


def _building(db: DbSession, user: User, building_id: uuid.UUID) -> Building:
    building = db.get(Building, building_id)
    if building is None or not access.in_building(db, user, building_id):
        raise _not_found()
    return building


def _number_key(number: str) -> tuple[int, str]:
    digits = "".join(ch for ch in number if ch.isdigit())
    return (int(digits) if digits else 0, number)


def _not_found() -> ApiError:
    return ApiError(404, ErrorCode.NOT_FOUND, "Not found")
