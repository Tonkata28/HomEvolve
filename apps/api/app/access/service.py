"""Unlocking an entrance (ACCESS01–08, AT08–AT12).

One press of the button is one row in `unlock_requests`:

    DENIED                      the person may not open this entrance (kept for the record)
    FAILED                      no controller on the entrance, or it is offline: nothing is queued
    SENT → EXECUTED | FAILED    the controller answered
    SENT → EXPIRED              no answer in time; the controller would refuse the command by now

Rights are read from the database on every press, so a person who moves out or loses a role
cannot open the door a second later (SEC06, AT10). Commands are never queued for a controller
that is offline: a command that runs minutes later, when nobody is waiting at the door, is a
security hole, not a feature (SEC07, AT12).
"""

import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession

from app.access import device_link
from app.access.models import AccessDevice, UnlockReason, UnlockRequest, UnlockStatus
from app.access.schemas import AccessOut, EntranceAccessOut, Relation, UnlockOut
from app.auth.models import User
from app.buildings import access
from app.buildings.models import (
    Building,
    Condominium,
    Entrance,
    MemberRole,
    Membership,
    Occupancy,
    OccupancyKind,
    Ownership,
    Person,
    Unit,
)
from app.db import utcnow
from app.errors import ApiError, ErrorCode
from app.rate_limit import limiter, limiter_enabled
from app.realtime import hub

# The controller must refuse a command older than this (the clock on it is set by NTP).
COMMAND_LIFETIME = timedelta(seconds=10)
# Feedback follows the full 3 s open + 10 s hold + 3 s close cycle.
# Keep the start deadline short, but allow completion and network delivery after it.
ANSWER_GRACE = timedelta(seconds=20)
# Presses per person per minute. Enough for a real door, too few to hammer the controller.
UNLOCKS_PER_MINUTE = 10

# When someone is several things on one entrance, the closest relation is shown.
_ORDER: list[Relation] = ["OWNER", "TENANT", "RESIDENT", "MANAGER"]


def entrances(db: DbSession, user: User, building_id: uuid.UUID) -> AccessOut:
    """The entrances of the building this person may open, with the state of their controllers."""
    building = db.get(Building, building_id)
    if building is None or not access.in_building(db, user, building_id):
        raise _not_found()

    relations = _relations(db, user, building_id)
    devices = {
        d.entrance_id: d
        for d in db.scalars(
            select(AccessDevice).where(
                AccessDevice.entrance_id.in_(relations.keys()), AccessDevice.revoked_at.is_(None)
            )
        )
    }
    items = []
    for entrance in sorted(building.entrances, key=lambda e: (e.sort_order, e.name)):
        if entrance.id not in relations:
            continue
        relation, unit = relations[entrance.id]
        device = devices.get(entrance.id)
        if device is not None and device.allowed_user_id is not None and device.allowed_user_id != user.id:
            device = None
        items.append(
            EntranceAccessOut(
                entrance_id=entrance.id,
                entrance=entrance.name,
                device_name=device.name if device else None,
                online=bool(device and device_link.links.is_online(device.id)),
                relation=relation,
                unit=unit,
            )
        )
    return AccessOut(building_name=building.name, entrances=items)


def unlock(db: DbSession, user: User, entrance_id: uuid.UUID, client_id: uuid.UUID) -> UnlockOut:
    """One press of the button. Pressing again with the same clientId returns the first result."""
    earlier = _by_client_id(db, user, client_id)
    if earlier is not None:
        return _out(_settle(db, earlier))

    entrance = db.get(Entrance, entrance_id)
    if entrance is None or not access.in_building(db, user, entrance.building_id):
        # Someone outside the building does not even learn that the entrance exists.
        raise _not_found()
    if limiter_enabled() and not limiter.hit(f"unlock:{user.id}", UNLOCKS_PER_MINUTE):
        raise ApiError(429, ErrorCode.RATE_LIMITED, "Too many unlock requests")

    request = UnlockRequest(user_id=user.id, client_id=client_id, entrance_id=entrance_id)
    device = db.scalar(
        select(AccessDevice).where(AccessDevice.entrance_id == entrance_id, AccessDevice.revoked_at.is_(None))
    )
    if entrance_id not in _relations(db, user, entrance.building_id) or (
        device is not None and device.allowed_user_id is not None and device.allowed_user_id != user.id
    ):
        _finish(request, UnlockStatus.DENIED, UnlockReason.NOT_ALLOWED)
    elif device is None:
        _finish(request, UnlockStatus.FAILED, UnlockReason.NO_DEVICE)
    elif not device_link.links.is_online(device.id):
        request.device_id = device.id
        _finish(request, UnlockStatus.FAILED, UnlockReason.DEVICE_OFFLINE)
    else:
        request.device_id = device.id
        request.status = UnlockStatus.SENT
        request.expires_at = utcnow() + COMMAND_LIFETIME

    db.add(request)
    try:
        # Saved before anything is sent, so the controller's answer always finds the row,
        # and a second identical request (double tap, retried network call) stops right here.
        db.commit()
    except IntegrityError:
        db.rollback()
        earlier = _by_client_id(db, user, client_id)
        if earlier is None:
            raise
        return _out(_settle(db, earlier))

    if device is not None and request.status == UnlockStatus.SENT and request.expires_at is not None:
        if not device_link.links.send_unlock(device.id, request.id, request.expires_at):
            _finish(request, UnlockStatus.FAILED, UnlockReason.DEVICE_OFFLINE)
            db.commit()
    return _out(request)


def request_status(db: DbSession, user: User, request_id: uuid.UUID) -> UnlockOut:
    """The state of one of my own requests; the app asks while it waits for the answer."""
    request = db.get(UnlockRequest, request_id)
    if request is None or request.user_id != user.id:
        raise _not_found()
    return _out(_settle(db, request))


def device_answered(db: DbSession, device_id: uuid.UUID, request_id: uuid.UUID, executed: bool) -> bool:
    """Called by the device link when a controller reports the result of a command.

    Accepted only from the controller the command was sent to, only once, and only while the
    command is still fresh. Returns False when the answer is ignored (unknown, late or repeated).
    """
    request = db.scalar(select(UnlockRequest).where(UnlockRequest.id == request_id).with_for_update())
    if (
        request is None
        or request.device_id != device_id
        or request.status != UnlockStatus.SENT
        or request.expires_at is None
        or utcnow() > request.expires_at + ANSWER_GRACE
    ):
        db.rollback()
        return False
    if executed:
        _finish(request, UnlockStatus.EXECUTED, None)
    else:
        _finish(request, UnlockStatus.FAILED, UnlockReason.DEVICE_ERROR)
    db.commit()
    if request.user_id is not None:
        hub.publish({request.user_id}, {"type": "unlock", "requestId": str(request.id)})
    return True


def _relations(
    db: DbSession, user: User, building_id: uuid.UUID
) -> dict[uuid.UUID, tuple[Relation, str | None]]:
    """entrance id → why this person may open it (and through which unit).

    Owners and people living in a unit of the entrance, and the managers of the entrance's
    condominium. Only current relations count: ended ones are history.
    """
    found: dict[uuid.UUID, list[tuple[Relation, str | None]]] = {}

    for table in (Ownership, Occupancy):
        rows = db.execute(
            select(Unit.entrance_id, Unit.number, table)
            .join(table, table.unit_id == Unit.id)
            .join(Person, Person.id == table.person_id)
            .join(Entrance, Entrance.id == Unit.entrance_id)
            .where(
                Entrance.building_id == building_id,
                Person.user_id == user.id,
                table.ended_at.is_(None),
            )
            .order_by(Unit.sort_order)
        )
        for entrance_id, number, link in rows:
            if isinstance(link, Ownership):
                relation: Relation = "OWNER"
            else:
                relation = "TENANT" if link.kind == OccupancyKind.TENANT else "RESIDENT"
            found.setdefault(entrance_id, []).append((relation, number))

    managed = db.scalars(
        select(Entrance.id)
        .join(Condominium, Condominium.id == Entrance.condominium_id)
        .join(Membership, Membership.condominium_id == Condominium.id)
        .join(Person, Person.id == Membership.person_id)
        .where(
            Entrance.building_id == building_id,
            Person.user_id == user.id,
            Membership.role == MemberRole.MANAGER,
            Membership.ended_at.is_(None),
        )
    )
    for entrance_id in managed:
        found.setdefault(entrance_id, []).append(("MANAGER", None))

    return {
        entrance_id: min(options, key=lambda option: _ORDER.index(option[0]))
        for entrance_id, options in found.items()
    }


def _settle(db: DbSession, request: UnlockRequest) -> UnlockRequest:
    """A command nobody answered in time is marked expired the first time someone looks at it."""
    if (
        request.status == UnlockStatus.SENT
        and request.expires_at is not None
        and utcnow() > request.expires_at + ANSWER_GRACE
    ):
        _finish(request, UnlockStatus.EXPIRED, UnlockReason.NO_ANSWER)
        db.commit()
    return request


def _finish(request: UnlockRequest, status: UnlockStatus, reason: UnlockReason | None) -> None:
    request.status = status
    request.reason = reason
    request.finished_at = utcnow()


def _by_client_id(db: DbSession, user: User, client_id: uuid.UUID) -> UnlockRequest | None:
    return db.scalar(
        select(UnlockRequest).where(UnlockRequest.user_id == user.id, UnlockRequest.client_id == client_id)
    )


def _out(request: UnlockRequest) -> UnlockOut:
    return UnlockOut(
        id=request.id,
        entrance_id=request.entrance_id,
        status=request.status,
        reason=request.reason,
        created_at=request.created_at,
        expires_at=request.expires_at,
        finished_at=request.finished_at,
    )


def _not_found() -> ApiError:
    return ApiError(404, ErrorCode.NOT_FOUND, "Not found")
