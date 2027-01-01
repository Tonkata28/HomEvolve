"""Buildings a person belongs to, and joining a building with a code."""

import uuid
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession
from sqlalchemy.orm import selectinload

from app.auth.models import User
from app.auth.passwords import verify_password
from app.buildings import access, history
from app.buildings.models import (
    BankAccount,
    Building,
    ChangeAction,
    Condominium,
    Entrance,
    JoinRequest,
    JoinRole,
    ManagementMode,
    ManagerInvite,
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
    AddUnitsIn,
    BankAccountOut,
    BuildingCardOut,
    BuildingHomeOut,
    EntranceOut,
    IncomingRequestOut,
    JoinRequestIn,
    LookupOut,
    ManagedEntranceOut,
    ManagementOut,
    MyBuildingOut,
    MyRequestOut,
    OverviewOut,
    RoleOut,
    UnitOut,
)
from app.db import local_today, utcnow
from app.errors import ApiError, ErrorCode
from app.notifications import service as notifications
from app.notifications.service import Kind

# ── reading ──


# ЗУЕС чл. 7, ал. 3: the declaration for the house book is due 15 days after joining.
HOUSE_BOOK_DAYS = timedelta(days=15)


def overview(db: DbSession, user: User) -> OverviewOut:
    """Everything the "Моите сгради" screen shows: my buildings with my roles, and my open requests."""
    roles_by_building: dict[uuid.UUID, list[RoleOut]] = {}
    buildings: dict[uuid.UUID, Building] = {}

    def add(building: Building, role: RoleOut) -> None:
        buildings[building.id] = building
        roles_by_building.setdefault(building.id, []).append(role)

    person = db.scalar(select(Person).where(Person.user_id == user.id))
    if person is not None:
        memberships = db.scalars(
            select(Membership)
            .where(Membership.person_id == person.id, Membership.ended_at.is_(None))
            .options(selectinload(Membership.person))
        ).all()
        # Read together, not one building at a time: each query is a trip to the database.
        managed = {
            c.id: c
            for c in db.scalars(
                select(Condominium)
                .where(Condominium.id.in_([m.condominium_id for m in memberships]))
                .options(selectinload(Condominium.building), selectinload(Condominium.entrances))
            )
        }
        for membership in memberships:
            if membership.role != MemberRole.MANAGER:
                continue  # controllers and cashiers get their own label later
            condominium = managed[membership.condominium_id]
            building = condominium.building
            whole = building.management_mode == ManagementMode.TOGETHER
            entrance = None if whole else ", ".join(e.name for e in condominium.entrances)
            add(building, RoleOut(kind="MANAGER", entrance=entrance, unit=None))

        for ownership in db.scalars(
            select(Ownership)
            .where(Ownership.person_id == person.id, Ownership.ended_at.is_(None))
            .options(_unit_with_building(Ownership))
        ):
            unit = ownership.unit
            add(unit.entrance.building, RoleOut(kind="OWNER", entrance=unit.entrance.name, unit=unit.number))

        for occupancy in db.scalars(
            select(Occupancy)
            .where(Occupancy.person_id == person.id, Occupancy.ended_at.is_(None))
            .options(_unit_with_building(Occupancy))
        ):
            unit = occupancy.unit
            add(
                unit.entrance.building,
                RoleOut(kind=occupancy.kind.value, entrance=unit.entrance.name, unit=unit.number),
            )

    requests = db.scalars(
        select(JoinRequest)
        .where(JoinRequest.user_id == user.id, JoinRequest.status == RequestStatus.PENDING)
        .order_by(JoinRequest.created_at.desc())
    ).all()

    return OverviewOut(
        buildings=[
            MyBuildingOut(**_card(b).model_dump(), roles=roles_by_building[b.id])
            for b in sorted(buildings.values(), key=lambda b: b.name)
        ],
        requests=[_my_request(r) for r in requests],
    )


def building_home(db: DbSession, user: User, building_id: uuid.UUID) -> BuildingHomeOut:
    """The start screen of one building: my roles, and the management summary if I manage here."""
    building = db.get(Building, building_id)
    mine = next((b for b in overview(db, user).buildings if b.id == building_id), None)
    if building is None or mine is None:
        # Someone without any role here learns nothing, not even that the building exists.
        raise ApiError(404, ErrorCode.NOT_FOUND, "Building not found")

    condominiums = db.scalars(
        select(Condominium)
        .where(Condominium.building_id == building_id)
        .options(selectinload(Condominium.entrances).selectinload(Entrance.units))
    ).all()
    managed_ids = {c.id for c in condominiums if access.is_manager(db, user, c.id)}

    management = None
    if managed_ids:
        unit_ids = [u.id for c in condominiums if c.id in managed_ids for e in c.entrances for u in e.units]
        owners = db.scalars(
            select(Person)
            .join(Ownership, Ownership.person_id == Person.id)
            .where(Ownership.unit_id.in_(unit_ids), Ownership.ended_at.is_(None))
        ).all()
        account = db.scalar(
            select(BankAccount)
            .where(BankAccount.condominium_id.in_(managed_ids), BankAccount.ended_at.is_(None))
            .order_by(BankAccount.created_at)
        )
        entrances = [
            ManagedEntranceOut(
                name=e.name,
                status=c.status.value,
                managed_by_me=c.id in managed_ids,
                unit_count=len(e.units),
                join_code=c.join_code if c.id in managed_ids else None,
                condominium_id=c.id,
            )
            for c in condominiums
            for e in c.entrances
        ]
        management = ManagementOut(
            pending_requests=sum(1 for r in incoming(db, user) if r.building_id == building_id),
            unconfirmed_owners=sum(1 for p in owners if p.user_id is None),
            owners=len(owners),
            entrances=sorted(entrances, key=lambda e: e.name),
            bank_account=BankAccountOut(
                holder=account.holder, iban_last4=account.iban[-4:], bank_name=account.bank_name
            )
            if account
            else None,
        )

    return BuildingHomeOut(
        building=_card(building),
        management_mode=building.management_mode,
        roles=mine.roles,
        management=management,
    )


def lookup(db: DbSession, code: str) -> LookupOut:
    """Finds the building behind a join code. Shows apartments, never the people in them."""
    condominium = _by_code(db, code)
    return LookupOut(
        building=_card(condominium.building),
        entrances=[
            EntranceOut(
                id=e.id,
                name=e.name,
                units=[UnitOut(id=u.id, number=u.number, floor=u.floor) for u in e.units],
            )
            for e in condominium.entrances
        ],
    )


def incoming(db: DbSession, user: User) -> list[IncomingRequestOut]:
    """Pending requests this person may decide: as a manager, or as the owner of the unit."""
    person = db.scalar(select(Person).where(Person.user_id == user.id))
    if person is None:
        return []
    managed = select(Membership.condominium_id).where(
        Membership.person_id == person.id,
        Membership.role == MemberRole.MANAGER,
        Membership.ended_at.is_(None),
    )
    owned = select(Ownership.unit_id).where(Ownership.person_id == person.id, Ownership.ended_at.is_(None))
    candidates = db.scalars(
        select(JoinRequest)
        .where(
            JoinRequest.status == RequestStatus.PENDING,
            JoinRequest.condominium_id.in_(managed) | JoinRequest.unit_id.in_(owned),
        )
        .order_by(JoinRequest.created_at)
    ).all()

    result = []
    for request in candidates:
        if not access.can_decide(db, user, request):
            continue
        requester = db.get(User, request.user_id)
        unit = request.unit
        book = [p.full_name for p in access.house_book_owners(db, unit.id)]
        result.append(
            IncomingRequestOut(
                id=request.id,
                building_id=unit.entrance.building_id,
                full_name=requester.full_name,
                email=requester.email,
                building_name=unit.entrance.building.name,
                entrance=unit.entrance.name,
                unit=unit.number,
                role=request.role,
                created_at=request.created_at,
                house_book_owners=book,
                matches_house_book=any(access.same_name(name, requester.full_name) for name in book),
            )
        )
    return result


# ── changing ──


def create_requests(db: DbSession, user: User, data: JoinRequestIn) -> list[MyRequestOut]:
    condominium = _by_code(db, data.code)
    allowed = {u.id: u for e in condominium.entrances for u in e.units}
    return _request_units(db, user, allowed, data.role, data.unit_ids)


def units_to_add(db: DbSession, user: User, building_id: uuid.UUID) -> LookupOut:
    """„Добави обект“: someone already in the building asks for one more unit without the code.

    Every entrance of the building is offered, also one with its own manager: the person is known
    here, and the request still goes to the manager of that unit, who checks it as with a code.
    Units the person already owns or lives in are left out.
    """
    building = _member_building(db, user, building_id)
    mine = _my_unit_ids(db, user, building_id)
    return LookupOut(
        building=_card(building),
        entrances=[
            EntranceOut(
                id=e.id,
                name=e.name,
                units=[UnitOut(id=u.id, number=u.number, floor=u.floor) for u in e.units if u.id not in mine],
            )
            for e in _entrances(db, building_id)
        ],
    )


def add_units(db: DbSession, user: User, building_id: uuid.UUID, data: AddUnitsIn) -> list[MyRequestOut]:
    _member_building(db, user, building_id)
    allowed = {u.id: u for e in _entrances(db, building_id) for u in e.units}
    return _request_units(db, user, allowed, data.role, data.unit_ids)


def _request_units(
    db: DbSession, user: User, allowed: dict[uuid.UUID, Unit], role: JoinRole, requested: list[uuid.UUID]
) -> list[MyRequestOut]:
    """One request per unit. Each goes to the condominium (and so the manager) of its own unit."""
    unit_ids = list(dict.fromkeys(requested))  # the same unit twice counts once
    if role == JoinRole.TENANT and len(unit_ids) != 1:
        raise ApiError(
            400, ErrorCode.VALIDATION_FAILED, "Validation failed", {"unitIds": "Избери един обект"}
        )

    if any(unit_id not in allowed for unit_id in unit_ids):
        # Units of another building (or, with a code, of another condominium) cannot be requested.
        raise ApiError(404, ErrorCode.NOT_FOUND, "Unit not found")

    for unit_id in unit_ids:
        if access.owns_unit(db, user, unit_id) or _lives_in(db, user, unit_id):
            raise ApiError(409, ErrorCode.ALREADY_JOINED, "Already linked to this unit")

    created = [
        JoinRequest(
            user_id=user.id,
            condominium_id=allowed[unit_id].entrance.condominium_id,
            unit_id=unit_id,
            role=role,
            status=RequestStatus.PENDING,
        )
        for unit_id in unit_ids
    ]
    db.add_all(created)
    try:
        db.flush()
    except IntegrityError:
        # The database allows one open request per person and unit.
        db.rollback()
        raise ApiError(409, ErrorCode.REQUEST_EXISTS, "A request for this unit is already waiting") from None
    for request in created:
        _notify_deciders(db, user, request, allowed[request.unit_id])
    db.commit()
    return [_my_request(r) for r in created]


def cancel(db: DbSession, user: User, request_id: uuid.UUID) -> None:
    request = db.get(JoinRequest, request_id)
    if request is None or request.user_id != user.id:
        raise ApiError(404, ErrorCode.NOT_FOUND, "Request not found")
    _require_pending(request)
    request.status = RequestStatus.CANCELLED
    request.decided_at = utcnow()
    db.commit()


def decide(
    db: DbSession, user: User, request_id: uuid.UUID, approve: bool, reason: str | None = None
) -> None:
    request = db.get(JoinRequest, request_id)
    # Someone who may not decide gets "not found", so request ids reveal nothing.
    if request is None or not access.can_decide(db, user, request):
        raise ApiError(404, ErrorCode.NOT_FOUND, "Request not found")
    _require_pending(request)

    request.status = RequestStatus.APPROVED if approve else RequestStatus.REJECTED
    request.decided_by_id = user.id
    request.decided_at = utcnow()
    if approve:
        requester = db.get(User, request.user_id)
        if request.role == JoinRole.OWNER:
            _confirm_owner(db, requester, request.unit_id)
        else:
            person = access.person_for(db, requester)
            db.add(Occupancy(unit_id=request.unit_id, person_id=person.id, kind=OccupancyKind.TENANT))
    unit = request.unit
    if not approve:
        action = ChangeAction.REQUEST_REJECTED
    elif request.role == JoinRole.OWNER:
        action = ChangeAction.OWNER_CONFIRMED
    else:
        action = ChangeAction.TENANT_CONFIRMED
    requester_name = db.get(User, request.user_id).full_name
    history.record(
        db,
        unit.entrance.building_id,
        user,
        action,
        f"{history.unit_subject(unit)} · {requester_name}",
        reason,
    )
    notifications.notify(
        db,
        [request.user_id],
        unit.entrance.building_id,
        Kind.JOIN_DECIDED,
        {
            "unit": unit.number,
            "entrance": unit.entrance.name,
            "role": request.role.value,
            "approved": approve,
        },
    )
    if approve:
        # ЗУЕС чл. 7, ал. 3: a new owner or tenant has 15 days to give the data for the house book.
        notifications.notify(
            db,
            [request.user_id],
            unit.entrance.building_id,
            Kind.HOUSE_BOOK_DUE,
            {
                "unit": unit.number,
                "entrance": unit.entrance.name,
                "unitId": str(unit.id),
                "due": (local_today() + HOUSE_BOOK_DAYS).isoformat(),
            },
        )
    db.commit()


def delete_building(db: DbSession, user: User, building_id: uuid.UUID, password: str) -> None:
    """The manager closes the building: everyone loses access at once, nothing new is charged.

    Nothing is erased: the journal and the cash book cannot be deleted (and must be kept by law),
    and who owned and managed what stays as history, ended at this moment. The manager must
    manage every entrance of the building; one entrance cannot close the others.
    """
    building = db.get(Building, building_id)
    if building is None or building.deleted_at is not None or not access.in_building(db, user, building_id):
        raise ApiError(404, ErrorCode.NOT_FOUND, "Building not found")
    condominiums = db.scalars(select(Condominium).where(Condominium.building_id == building_id)).all()
    if not all(access.is_manager(db, user, c.id) for c in condominiums):
        raise ApiError(403, ErrorCode.FORBIDDEN, "Only a manager of every entrance")
    if not verify_password(user.password_hash, password):
        raise ApiError.invalid_credentials()

    now = utcnow()
    members = access.building_user_ids(db, building_id)
    condominium_ids = [c.id for c in condominiums]
    unit_ids = (
        select(Unit.id)
        .join(Entrance, Entrance.id == Unit.entrance_id)
        .where(Entrance.building_id == building_id)
    )
    db.execute(
        update(Membership)
        .where(Membership.condominium_id.in_(condominium_ids), Membership.ended_at.is_(None))
        .values(ended_at=now)
    )
    for table in (Ownership, Occupancy):
        db.execute(
            update(table).where(table.unit_id.in_(unit_ids), table.ended_at.is_(None)).values(ended_at=now)
        )
    db.execute(
        update(JoinRequest)
        .where(JoinRequest.condominium_id.in_(condominium_ids), JoinRequest.status == RequestStatus.PENDING)
        .values(status=RequestStatus.CANCELLED, decided_at=now)
    )
    db.execute(
        update(ManagerInvite)
        .where(ManagerInvite.condominium_id.in_(condominium_ids), ManagerInvite.used_at.is_(None))
        .values(expires_at=now)
    )
    building.deleted_at = now
    building.deleted_by_id = user.id
    notifications.notify(
        db,
        members,
        building_id,
        Kind.BUILDING_DELETED,
        {"buildingName": building.name, "by": user.full_name},
        skip=user.id,
    )
    db.commit()


# ── helpers ──


def _notify_deciders(db: DbSession, user: User, request: JoinRequest, unit: Unit) -> None:
    """The people who can approve: the managers, or the unit's registered owners for a tenant."""
    managers = set(
        db.scalars(
            select(Person.user_id)
            .join(Membership, Membership.person_id == Person.id)
            .where(
                Membership.condominium_id == request.condominium_id,
                Membership.role == MemberRole.MANAGER,
                Membership.ended_at.is_(None),
                Person.user_id.is_not(None),
            )
        )
    )
    owners = set(
        db.scalars(
            select(Person.user_id)
            .join(Ownership, Ownership.person_id == Person.id)
            .where(Ownership.unit_id == unit.id, Ownership.ended_at.is_(None), Person.user_id.is_not(None))
        )
    )
    deciders = owners if request.role == JoinRole.TENANT and owners else managers
    notifications.notify(
        db,
        deciders,
        unit.entrance.building_id,
        Kind.JOIN_REQUEST,
        {
            "name": user.full_name,
            "unit": unit.number,
            "entrance": unit.entrance.name,
            "role": request.role.value,
        },
        skip=user.id,
    )


def _confirm_owner(db: DbSession, requester: User, unit_id: uuid.UUID) -> None:
    """Links the account to the owner from the house book with the same name, so the unit does
    not end up with the same owner twice. A different name is added as a co-owner."""
    match = next(
        (
            p
            for p in access.house_book_owners(db, unit_id)
            if access.same_name(p.full_name, requester.full_name)
        ),
        None,
    )
    existing = db.scalar(select(Person).where(Person.user_id == requester.id))
    if match is not None and existing is None:
        match.user_id = requester.id  # the house-book record becomes this account's person
        return
    person = existing or access.person_for(db, requester)
    if match is not None:
        # The person already has a record from another unit: the house-book row is replaced.
        db.execute(
            update(Ownership)
            .where(
                Ownership.unit_id == unit_id, Ownership.person_id == match.id, Ownership.ended_at.is_(None)
            )
            .values(ended_at=utcnow())
        )
    db.add(Ownership(unit_id=unit_id, person_id=person.id))


def _by_code(db: DbSession, code: str) -> Condominium:
    condominium = db.scalar(
        select(Condominium)
        .where(Condominium.join_code == code)
        .options(selectinload(Condominium.entrances).selectinload(Entrance.units))
    )
    if condominium is None or condominium.building.deleted_at is not None:
        raise ApiError(404, ErrorCode.JOIN_CODE_NOT_FOUND, "No building with this code")
    return condominium


def _member_building(db: DbSession, user: User, building_id: uuid.UUID) -> Building:
    building = db.get(Building, building_id)
    # Someone outside the building gets "not found", as with every other building page.
    if building is None or building.deleted_at is not None or not access.in_building(db, user, building_id):
        raise ApiError(404, ErrorCode.NOT_FOUND, "Building not found")
    return building


def _entrances(db: DbSession, building_id: uuid.UUID) -> list[Entrance]:
    return list(
        db.scalars(
            select(Entrance)
            .where(Entrance.building_id == building_id)
            .order_by(Entrance.sort_order)
            .options(selectinload(Entrance.units))
        )
    )


def _my_unit_ids(db: DbSession, user: User, building_id: uuid.UUID) -> set[uuid.UUID]:
    ids: set[uuid.UUID] = set()
    for table in (Ownership, Occupancy):
        ids.update(
            db.scalars(
                select(table.unit_id)
                .join(Person, Person.id == table.person_id)
                .join(Unit, Unit.id == table.unit_id)
                .join(Entrance, Entrance.id == Unit.entrance_id)
                .where(
                    Entrance.building_id == building_id, table.ended_at.is_(None), Person.user_id == user.id
                )
            )
        )
    return ids


def _lives_in(db: DbSession, user: User, unit_id: uuid.UUID) -> bool:
    return (
        db.scalar(
            select(Occupancy.id)
            .join(Person, Person.id == Occupancy.person_id)
            .where(Occupancy.unit_id == unit_id, Occupancy.ended_at.is_(None), Person.user_id == user.id)
        )
        is not None
    )


def _require_pending(request: JoinRequest) -> None:
    if request.status != RequestStatus.PENDING:
        raise ApiError(409, ErrorCode.REQUEST_NOT_PENDING, "The request was already decided")


def _unit_with_building(table: type[Ownership] | type[Occupancy]):
    return selectinload(table.unit).selectinload(Unit.entrance).selectinload(Entrance.building)


def _card(building: Building) -> BuildingCardOut:
    return BuildingCardOut(
        id=building.id,
        name=building.name,
        address=building.address,
        city=building.city,
        photo_url=building.photo_url,
    )


def _my_request(request: JoinRequest) -> MyRequestOut:
    unit: Unit = request.unit
    return MyRequestOut(
        id=request.id,
        building=_card(unit.entrance.building),
        entrance=unit.entrance.name,
        unit=unit.number,
        role=request.role,
        status=request.status,
        created_at=request.created_at,
    )
