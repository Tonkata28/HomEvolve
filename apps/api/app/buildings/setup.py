"""Creating a building (Figma row 3) and inviting managers for entrances without one."""

import secrets
import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.auth.tokens import random_token, sha256
from app.buildings import access, history
from app.buildings.models import (
    BankAccount,
    Building,
    ChangeAction,
    Condominium,
    CondominiumStatus,
    Entrance,
    JoinRequest,
    JoinRole,
    ManagementMode,
    ManagerInvite,
    MemberRole,
    Membership,
    Ownership,
    Person,
    RequestStatus,
    Unit,
)
from app.buildings.schemas import (
    JOIN_CODE_ALPHABET,
    JOIN_CODE_LENGTH,
    BuildingCardOut,
    CreateBuildingIn,
    CreatedBuildingOut,
    CreatedEntranceOut,
    InviteInfoOut,
    InviteOut,
)
from app.config import get_settings
from app.db import utcnow
from app.errors import ApiError, ErrorCode
from app.providers.regions import is_region, region_of

INVITE_TTL = timedelta(days=7)


def new_join_code(db: DbSession) -> str:
    """A random code that no other condominium uses."""
    while True:
        code = "".join(secrets.choice(JOIN_CODE_ALPHABET) for _ in range(JOIN_CODE_LENGTH))
        if db.scalar(select(Condominium.id).where(Condominium.join_code == code)) is None:
            return code


def create_structure(
    db: DbSession,
    *,
    name: str,
    address: str,
    city: str,
    mode: ManagementMode,
    entrances: dict[str, list[tuple[str, int]]],
    postal_code: str | None = None,
    region: str | None = None,
    created_by: User | None = None,
    codes: dict[str, str] | None = None,
) -> dict[str, Condominium]:
    """Creates a building with its entrances and apartments.

    TOGETHER: one condominium for all entrances. SEPARATE: one per entrance.
    Returns the condominium of each entrance, keyed by entrance name.
    """
    building = Building(
        name=name,
        address=address,
        city=city,
        region=region if is_region(region) else region_of(city),
        postal_code=postal_code,
        management_mode=mode,
        created_by_id=created_by.id if created_by else None,
    )
    db.add(building)
    db.flush()

    codes = codes or {}

    def condominium(code_key: str) -> Condominium:
        created = Condominium(
            building_id=building.id,
            status=CondominiumStatus.AWAITING_MANAGER,
            join_code=codes.get(code_key) or new_join_code(db),
        )
        db.add(created)
        db.flush()
        return created

    shared = condominium("*") if mode == ManagementMode.TOGETHER else None
    result: dict[str, Condominium] = {}
    for order, (entrance_name, units) in enumerate(entrances.items()):
        owner = shared or condominium(entrance_name)
        entrance = Entrance(
            building_id=building.id, name=entrance_name, sort_order=order, condominium_id=owner.id
        )
        db.add(entrance)
        db.flush()
        db.add_all(
            Unit(entrance_id=entrance.id, number=number, floor=floor, sort_order=i)
            for i, (number, floor) in enumerate(units)
        )
        result[entrance_name] = owner
    db.flush()
    return result


def make_manager(db: DbSession, user: User, condominium: Condominium) -> None:
    person = access.person_for(db, user)
    db.add(Membership(condominium_id=condominium.id, person_id=person.id, role=MemberRole.MANAGER))
    condominium.status = CondominiumStatus.ACTIVE
    db.flush()


def find_unit(db: DbSession, condominium: Condominium, entrance: str, number: str) -> Unit | None:
    return db.scalar(
        select(Unit)
        .join(Entrance)
        .where(Entrance.condominium_id == condominium.id, Entrance.name == entrance, Unit.number == number)
    )


def create_building(db: DbSession, user: User, data: CreateBuildingIn) -> CreatedBuildingOut:
    names = [e.name for e in data.entrances]
    if len(set(names)) != len(names):
        raise _invalid("entrances", "Входовете трябва да имат различни имена")
    for entrance in data.entrances:
        numbers = [u.number for u in entrance.units]
        if len(set(numbers)) != len(numbers):
            raise _invalid("entrances", f"Във Вход {entrance.name} има повтарящи се номера")

    if data.management_mode == ManagementMode.TOGETHER:
        managed = set(names)
    else:
        managed = set(data.managed_entrances)
        if not managed or not managed <= set(names):
            raise _invalid("managedEntrances", "Избери поне един вход, който управляваш")

    condos = create_structure(
        db,
        name=data.name,
        address=data.address,
        city=data.city,
        postal_code=data.postal_code,
        region=data.region,
        mode=data.management_mode,
        entrances={e.name: [(u.number, u.floor) for u in e.units] for e in data.entrances},
        created_by=user,
    )

    for condominium in {id(c): c for name, c in condos.items() if name in managed}.values():
        make_manager(db, user, condominium)
        db.add(
            BankAccount(
                condominium_id=condominium.id,
                holder=data.bank_account.holder,
                iban=data.bank_account.iban,
                bank_name=data.bank_account.bank_name,
            )
        )

    # Owners from the house book. Most of them have no account (yet).
    for entrance in data.entrances:
        for unit_in in entrance.units:
            if not unit_in.owners:
                continue
            unit = find_unit(db, condos[entrance.name], entrance.name, unit_in.number)
            for owner_name in dict.fromkeys(unit_in.owners):  # the same name twice counts once
                person = Person(full_name=owner_name)
                db.add(person)
                db.flush()
                db.add(Ownership(unit_id=unit.id, person_id=person.id))

    if data.my_unit is not None:
        condominium = condos.get(data.my_unit.entrance)
        unit = find_unit(db, condominium, data.my_unit.entrance, data.my_unit.number) if condominium else None
        if unit is None:
            raise _invalid("myUnit", "Избери апартамента си")
        if data.my_unit.entrance in managed:
            # In an entrance I manage, I am simply the owner: nobody else could approve it.
            db.add(Ownership(unit_id=unit.id, person_id=access.person_for(db, user).id))
        else:
            # In someone else's entrance it is an ordinary request to that entrance's manager.
            db.add(
                JoinRequest(
                    user_id=user.id,
                    condominium_id=condominium.id,
                    unit_id=unit.id,
                    role=JoinRole.OWNER,
                    status=RequestStatus.PENDING,
                )
            )

    db.commit()

    building_id = next(iter(condos.values())).building_id
    if data.management_mode == ManagementMode.TOGETHER:
        shared = next(iter(condos.values()))
        rows = [
            CreatedEntranceOut(
                condominium_id=shared.id, name="", join_code=shared.join_code, managed_by_me=True
            )
        ]
    else:
        rows = [
            CreatedEntranceOut(
                condominium_id=c.id, name=name, join_code=c.join_code, managed_by_me=name in managed
            )
            for name, c in condos.items()
        ]
    return CreatedBuildingOut(
        building_id=building_id, name=data.name, management_mode=data.management_mode, entrances=rows
    )


# ── manager invites ──


def create_invite(db: DbSession, user: User, condominium_id: uuid.UUID) -> InviteOut:
    condominium = db.get(Condominium, condominium_id)
    if condominium is None or not _manages_in_building(db, user, condominium.building_id):
        raise ApiError(404, ErrorCode.NOT_FOUND, "Entrance not found")
    if condominium.status != CondominiumStatus.AWAITING_MANAGER:
        raise ApiError(409, ErrorCode.ALREADY_MANAGED, "This entrance already has a manager")

    token = random_token()
    invite = ManagerInvite(
        condominium_id=condominium.id,
        token_hash=sha256(token),
        created_by_id=user.id,
        expires_at=utcnow() + INVITE_TTL,
    )
    db.add(invite)
    history.record(
        db,
        condominium.building_id,
        user,
        ChangeAction.MANAGER_INVITED,
        history.entrances_subject(db, condominium.id),
    )
    db.commit()
    return InviteOut(url=f"{get_settings().app_web_url}/invite/{token}", expires_at=invite.expires_at)


def invite_info(db: DbSession, token: str) -> InviteInfoOut:
    invite = _live_invite(db, token)
    condominium = invite.condominium
    building = condominium.building
    return InviteInfoOut(
        building=BuildingCardOut(
            id=building.id,
            name=building.name,
            address=building.address,
            city=building.city,
            photo_url=building.photo_url,
        ),
        entrances=[e.name for e in condominium.entrances],
    )


def accept_invite(db: DbSession, user: User, token: str) -> None:
    invite = _live_invite(db, token)
    if invite.condominium.status != CondominiumStatus.AWAITING_MANAGER:
        raise ApiError(409, ErrorCode.ALREADY_MANAGED, "This entrance already has a manager")
    make_manager(db, user, invite.condominium)
    invite.used_at = utcnow()
    invite.used_by_id = user.id
    history.record(
        db,
        invite.condominium.building_id,
        user,
        ChangeAction.MANAGER_JOINED,
        history.entrances_subject(db, invite.condominium_id),
    )
    db.commit()


def _live_invite(db: DbSession, token: str) -> ManagerInvite:
    invite = db.scalar(select(ManagerInvite).where(ManagerInvite.token_hash == sha256(token)))
    if invite is None or invite.used_at is not None or invite.expires_at < utcnow():
        raise ApiError.token_invalid()
    return invite


def _manages_in_building(db: DbSession, user: User, building_id: uuid.UUID) -> bool:
    condominium_ids = db.scalars(select(Condominium.id).where(Condominium.building_id == building_id))
    return any(access.is_manager(db, user, cid) for cid in condominium_ids)


def _invalid(field: str, message: str) -> ApiError:
    return ApiError(400, ErrorCode.VALIDATION_FAILED, "Validation failed", {field: message})
