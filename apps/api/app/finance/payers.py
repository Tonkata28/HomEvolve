"""Who of the owner and the tenant pays each fee category of a rented unit.

For the condominium nothing changes: the unit owes every charge, either of them may pay it, and the
manager sees one debt per unit. How the two share it is their lease, so only the owner sets it.

The split applies only while the unit has both an owner with an account and a tenant. Without an
owner in the app the tenant is the one who sees and pays everything; without a tenant, the owner.

Default when nothing is stored: the repair fund is the owner's (it is by ideal parts, tied to the
property: ЗУЕС чл. 50); the running costs are paid by whoever lives there.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings import access
from app.buildings.models import Occupancy, OccupancyKind, Person
from app.db import utcnow
from app.errors import ApiError, ErrorCode
from app.finance.models import FeeCategory, FeePayer, UnitFeePayer
from app.finance.schemas import FeePayerOut, FeePayersIn, FeePayersOut

DEFAULT = {category: FeePayer.TENANT for category in FeeCategory} | {FeeCategory.REPAIR_FUND: FeePayer.OWNER}


def has_tenant(db: DbSession, unit_id: uuid.UUID) -> bool:
    return (
        db.scalar(
            select(Occupancy.id).where(
                Occupancy.unit_id == unit_id,
                Occupancy.kind == OccupancyKind.TENANT,
                Occupancy.ended_at.is_(None),
            )
        )
        is not None
    )


def split_applies(db: DbSession, unit_id: uuid.UUID) -> bool:
    return access.unit_has_registered_owner(db, unit_id) and has_tenant(db, unit_id)


def payer_map(db: DbSession, unit_id: uuid.UUID) -> dict[FeeCategory, FeePayer] | None:
    """Each category's payer, or None when the unit is not shared between an owner and a tenant."""
    if not split_applies(db, unit_id):
        return None
    stored = db.scalars(select(UnitFeePayer).where(UnitFeePayer.unit_id == unit_id)).all()
    return DEFAULT | {row.category: row.payer for row in stored}


def side_of(db: DbSession, user: User | None, unit_id: uuid.UUID) -> FeePayer | None:
    """Which side the viewer is on: the owner, the tenant, or neither (family, the manager)."""
    if user is None:
        return None
    if access.owns_unit(db, user, unit_id):
        return FeePayer.OWNER
    tenant = db.scalar(
        select(Occupancy.id)
        .join(Person, Person.id == Occupancy.person_id)
        .where(
            Occupancy.unit_id == unit_id,
            Occupancy.kind == OccupancyKind.TENANT,
            Occupancy.ended_at.is_(None),
            Person.user_id == user.id,
        )
    )
    return FeePayer.TENANT if tenant is not None else None


def get_payers(db: DbSession, user: User, unit_id: uuid.UUID) -> FeePayersOut:
    if not access.can_pay(db, user, unit_id):
        raise ApiError(404, ErrorCode.NOT_FOUND, "Not found")
    payers = payer_map(db, unit_id)
    return FeePayersOut(
        applies=payers is not None,
        can_edit=payers is not None and access.owns_unit(db, user, unit_id),
        payers=[FeePayerOut(category=c, payer=p) for c, p in (payers or {}).items()],
    )


def set_payers(db: DbSession, user: User, unit_id: uuid.UUID, data: FeePayersIn) -> FeePayersOut:
    if not access.owns_unit(db, user, unit_id):
        # A tenant may read the split but not change it; anyone else does not see the unit at all.
        if access.can_pay(db, user, unit_id):
            raise ApiError(403, ErrorCode.FORBIDDEN, "Only the owner sets this")
        raise ApiError(404, ErrorCode.NOT_FOUND, "Not found")
    if not split_applies(db, unit_id):
        raise ApiError(
            400, ErrorCode.VALIDATION_FAILED, "No tenant", {"_": "Обектът няма наемател в приложението"}
        )
    stored = {
        row.category: row for row in db.scalars(select(UnitFeePayer).where(UnitFeePayer.unit_id == unit_id))
    }
    for item in data.payers:
        row = stored.get(item.category)
        if item.payer == DEFAULT[item.category]:
            if row is not None:
                db.delete(row)  # back to the default: nothing to keep
        elif row is None:
            db.add(UnitFeePayer(unit_id=unit_id, category=item.category, payer=item.payer))
        else:
            row.payer = item.payer
            row.updated_at = utcnow()
    db.commit()
    return get_payers(db, user, unit_id)
