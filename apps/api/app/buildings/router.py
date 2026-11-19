"""HTTP endpoints for "Моите сгради" and joining a building."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session as DbSession

from app.auth.router import CurrentUser
from app.buildings import service, setup, units
from app.buildings.schemas import (
    AboutOut,
    BuildingHomeOut,
    CreateBuildingIn,
    CreatedBuildingOut,
    DeleteBuildingIn,
    IncomingRequestOut,
    InviteInfoOut,
    InviteOut,
    JoinRequestIn,
    LookupIn,
    LookupOut,
    MyRequestOut,
    MyUnitsOut,
    OverviewOut,
    RegisterOut,
    UnitDetailOut,
)
from app.db import get_db
from app.rate_limit import sensitive_limit

router = APIRouter(tags=["buildings"])

Db = Annotated[DbSession, Depends(get_db)]


@router.get("/buildings/{building_id}/home")
def building_home(building_id: uuid.UUID, user: CurrentUser, db: Db) -> BuildingHomeOut:
    return service.building_home(db, user, building_id)


@router.get("/my-buildings")
def my_buildings(user: CurrentUser, db: Db) -> OverviewOut:
    return service.overview(db, user)


# Limited like a password: join codes must not be guessable by trying many.
@router.post("/join/lookup", dependencies=[Depends(sensitive_limit)])
def lookup(body: LookupIn, user: CurrentUser, db: Db) -> LookupOut:
    return service.lookup(db, body.code)


@router.post("/join-requests", status_code=201, dependencies=[Depends(sensitive_limit)])
def create_requests(body: JoinRequestIn, user: CurrentUser, db: Db) -> list[MyRequestOut]:
    return service.create_requests(db, user, body)


@router.delete("/join-requests/{request_id}", status_code=204)
def cancel_request(request_id: uuid.UUID, user: CurrentUser, db: Db) -> None:
    service.cancel(db, user, request_id)


@router.get("/join-requests/incoming")
def incoming_requests(user: CurrentUser, db: Db) -> list[IncomingRequestOut]:
    return service.incoming(db, user)


@router.post("/join-requests/{request_id}/approve", status_code=204)
def approve_request(request_id: uuid.UUID, user: CurrentUser, db: Db) -> None:
    service.decide(db, user, request_id, approve=True)


@router.post("/join-requests/{request_id}/reject", status_code=204)
def reject_request(request_id: uuid.UUID, user: CurrentUser, db: Db) -> None:
    service.decide(db, user, request_id, approve=False)


@router.post("/buildings", status_code=201)
def create_building(body: CreateBuildingIn, user: CurrentUser, db: Db) -> CreatedBuildingOut:
    return setup.create_building(db, user, body)


@router.post("/condominiums/{condominium_id}/manager-invites", status_code=201)
def create_manager_invite(condominium_id: uuid.UUID, user: CurrentUser, db: Db) -> InviteOut:
    return setup.create_invite(db, user, condominium_id)


# Limited like a password: invite links must not be guessable.
@router.get("/manager-invites/{token}", dependencies=[Depends(sensitive_limit)])
def manager_invite(token: str, user: CurrentUser, db: Db) -> InviteInfoOut:
    return setup.invite_info(db, token)


@router.post("/manager-invites/{token}/accept", status_code=204, dependencies=[Depends(sensitive_limit)])
def accept_manager_invite(token: str, user: CurrentUser, db: Db) -> None:
    setup.accept_invite(db, user, token)


# ── the "Сграда" section ──


@router.get("/buildings/{building_id}/my-units")
def my_units(building_id: uuid.UUID, user: CurrentUser, db: Db) -> MyUnitsOut:
    return units.my_units(db, user, building_id)


@router.get("/units/{unit_id}")
def unit(unit_id: uuid.UUID, user: CurrentUser, db: Db) -> UnitDetailOut:
    return units.unit(db, user, unit_id)


@router.get("/buildings/{building_id}/about")
def about(building_id: uuid.UUID, user: CurrentUser, db: Db) -> AboutOut:
    return units.about(db, user, building_id)


@router.get("/buildings/{building_id}/register")
def register(building_id: uuid.UUID, user: CurrentUser, db: Db) -> RegisterOut:
    return units.register(db, user, building_id)


@router.delete("/buildings/{building_id}", status_code=204, dependencies=[Depends(sensitive_limit)])
def delete_building(building_id: uuid.UUID, body: DeleteBuildingIn, user: CurrentUser, db: Db) -> None:
    """The manager closes the building; see service.delete_building for what stays."""
    service.delete_building(db, user, building_id, body.password)
