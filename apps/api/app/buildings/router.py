"""HTTP endpoints for "Моите сгради" and joining a building."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session as DbSession

from app.auth.router import CurrentUser
from app.buildings import dossier, history, house_book, invite_poster, registers, service, setup, units
from app.buildings.schemas import (
    AboutOut,
    AbsenceIn,
    AddUnitsIn,
    AnimalIn,
    BuildingHomeOut,
    BuildingPeopleOut,
    CompanyIn,
    CreateBuildingIn,
    CreatedBuildingOut,
    DecisionIn,
    DeleteBuildingIn,
    DevicesOut,
    DossierOut,
    HistoryOut,
    HouseholdIn,
    IncomingRequestOut,
    InviteInfoOut,
    InviteOut,
    JoinRequestIn,
    LookupIn,
    LookupOut,
    MyRequestOut,
    MyUnitsOut,
    OverviewOut,
    PersonBookIn,
    RegisterOut,
    RepresentativeIn,
    SupportContactIn,
    SupportContactOut,
    SupportContactsOut,
    UnitBookIn,
    UnitDetailOut,
    UsageIn,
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


@router.get("/buildings/{building_id}/add-units")
def units_to_add(building_id: uuid.UUID, user: CurrentUser, db: Db) -> LookupOut:
    return service.units_to_add(db, user, building_id)


@router.post("/buildings/{building_id}/add-units", status_code=201, dependencies=[Depends(sensitive_limit)])
def add_units(building_id: uuid.UUID, body: AddUnitsIn, user: CurrentUser, db: Db) -> list[MyRequestOut]:
    return service.add_units(db, user, building_id, body)


@router.delete("/join-requests/{request_id}", status_code=204)
def cancel_request(request_id: uuid.UUID, user: CurrentUser, db: Db) -> None:
    service.cancel(db, user, request_id)


@router.get("/join-requests/incoming")
def incoming_requests(user: CurrentUser, db: Db) -> list[IncomingRequestOut]:
    return service.incoming(db, user)


@router.post("/join-requests/{request_id}/approve", status_code=204)
def approve_request(request_id: uuid.UUID, user: CurrentUser, db: Db, body: DecisionIn | None = None) -> None:
    service.decide(db, user, request_id, approve=True, reason=body.reason if body else None)


@router.post("/join-requests/{request_id}/reject", status_code=204)
def reject_request(request_id: uuid.UUID, user: CurrentUser, db: Db, body: DecisionIn | None = None) -> None:
    service.decide(db, user, request_id, approve=False, reason=body.reason if body else None)


@router.post("/buildings", status_code=201)
def create_building(body: CreateBuildingIn, user: CurrentUser, db: Db) -> CreatedBuildingOut:
    return setup.create_building(db, user, body)


@router.post("/condominiums/{condominium_id}/manager-invites", status_code=201)
def create_manager_invite(condominium_id: uuid.UUID, user: CurrentUser, db: Db) -> InviteOut:
    return setup.create_invite(db, user, condominium_id)


@router.get("/condominiums/{condominium_id}/invite-qr.svg")
def invite_qr(condominium_id: uuid.UUID, user: CurrentUser, db: Db) -> Response:
    """The QR code of the join link, for the manager's screen."""
    return Response(invite_poster.qr_svg(db, user, condominium_id), media_type="image/svg+xml")


@router.get("/condominiums/{condominium_id}/invite-poster.pdf")
def invite_poster_pdf(condominium_id: uuid.UUID, user: CurrentUser, db: Db) -> Response:
    """The same QR code as an A4 page to print and hang in the entrance."""
    return Response(
        invite_poster.poster_pdf(db, user, condominium_id),
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="pokana-homevolve.pdf"'},
    )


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


@router.put("/units/{unit_id}/book")
def edit_unit_book(unit_id: uuid.UUID, body: UnitBookIn, user: CurrentUser, db: Db) -> UnitDetailOut:
    """Purpose, area and ideal parts from the book of the condominium (only the manager)."""
    return units.edit_book(db, user, unit_id, body)


# ── the dossier of a unit (ЗУЕС чл. 7): people, months away, animals, how it is used ──


@router.get("/units/{unit_id}/dossier")
def unit_dossier(unit_id: uuid.UUID, user: CurrentUser, db: Db) -> DossierOut:
    return dossier.dossier(db, user, unit_id)


@router.post("/units/{unit_id}/household")
def add_household(unit_id: uuid.UUID, body: HouseholdIn, user: CurrentUser, db: Db) -> DossierOut:
    return dossier.add_household(db, user, unit_id, body)


@router.put("/units/{unit_id}/people/{person_id}")
def edit_person(
    unit_id: uuid.UUID, person_id: uuid.UUID, body: PersonBookIn, user: CurrentUser, db: Db
) -> DossierOut:
    return dossier.edit_person(db, user, unit_id, person_id, body)


@router.delete("/units/{unit_id}/people/{person_id}")
def remove_household(
    unit_id: uuid.UUID, person_id: uuid.UUID, user: CurrentUser, db: Db, reason: str | None = None
) -> DossierOut:
    return dossier.remove_household(db, user, unit_id, person_id, reason)


@router.post("/units/{unit_id}/animals")
def add_animal(unit_id: uuid.UUID, body: AnimalIn, user: CurrentUser, db: Db) -> DossierOut:
    return dossier.add_animal(db, user, unit_id, body)


@router.delete("/units/{unit_id}/animals/{animal_id}")
def remove_animal(
    unit_id: uuid.UUID, animal_id: uuid.UUID, user: CurrentUser, db: Db, reason: str | None = None
) -> DossierOut:
    return dossier.remove_animal(db, user, unit_id, animal_id, reason)


@router.post("/units/{unit_id}/absences")
def add_absence(unit_id: uuid.UUID, body: AbsenceIn, user: CurrentUser, db: Db) -> DossierOut:
    return dossier.add_absence(db, user, unit_id, body)


@router.delete("/units/{unit_id}/absences/{absence_id}")
def remove_absence(
    unit_id: uuid.UUID, absence_id: uuid.UUID, user: CurrentUser, db: Db, reason: str | None = None
) -> DossierOut:
    return dossier.remove_absence(db, user, unit_id, absence_id, reason)


@router.post("/units/{unit_id}/companies")
def add_company(unit_id: uuid.UUID, body: CompanyIn, user: CurrentUser, db: Db) -> DossierOut:
    """A company as an owner (only the manager)."""
    return dossier.add_company(db, user, unit_id, body)


@router.put("/units/{unit_id}/companies/{person_id}/representative")
def set_representative(
    unit_id: uuid.UUID, person_id: uuid.UUID, body: RepresentativeIn, user: CurrentUser, db: Db
) -> DossierOut:
    return dossier.set_representative(db, user, unit_id, person_id, body)


@router.put("/units/{unit_id}/usage")
def set_usage(unit_id: uuid.UUID, body: UsageIn, user: CurrentUser, db: Db) -> DossierOut:
    return dossier.set_usage(db, user, unit_id, body)


@router.get("/buildings/{building_id}/house-book.pdf")
def house_book_pdf(building_id: uuid.UUID, user: CurrentUser, db: Db) -> Response:
    """The house book as it is now, for printing (ЗУЕС чл. 7; the manager and the controller)."""
    content, name = house_book.house_book_pdf(db, user, building_id)
    return Response(
        content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.get("/buildings/{building_id}/about")
def about(building_id: uuid.UUID, user: CurrentUser, db: Db) -> AboutOut:
    return units.about(db, user, building_id)


@router.get("/buildings/{building_id}/register")
def register(building_id: uuid.UUID, user: CurrentUser, db: Db) -> RegisterOut:
    return units.register(db, user, building_id)


@router.get("/buildings/{building_id}/people")
def people(building_id: uuid.UUID, user: CurrentUser, db: Db) -> BuildingPeopleOut:
    return registers.people(db, user, building_id)


@router.get("/buildings/{building_id}/devices")
def devices(building_id: uuid.UUID, user: CurrentUser, db: Db) -> DevicesOut:
    return registers.devices(db, user, building_id)


@router.get("/buildings/{building_id}/support-contacts")
def support_contacts(building_id: uuid.UUID, user: CurrentUser, db: Db) -> SupportContactsOut:
    return registers.support_contacts(db, user, building_id)


@router.post("/buildings/{building_id}/support-contacts", status_code=201)
def add_support_contact(
    building_id: uuid.UUID, body: SupportContactIn, user: CurrentUser, db: Db
) -> SupportContactOut:
    return registers.add_support_contact(db, user, building_id, body)


@router.put("/support-contacts/{contact_id}")
def edit_support_contact(
    contact_id: uuid.UUID, body: SupportContactIn, user: CurrentUser, db: Db
) -> SupportContactOut:
    return registers.edit_support_contact(db, user, contact_id, body)


@router.delete("/support-contacts/{contact_id}", status_code=204)
def delete_support_contact(
    contact_id: uuid.UUID, user: CurrentUser, db: Db, reason: str | None = None
) -> None:
    registers.delete_support_contact(db, user, contact_id, reason)


@router.get("/buildings/{building_id}/history")
def change_history(building_id: uuid.UUID, user: CurrentUser, db: Db) -> HistoryOut:
    return history.history(db, user, building_id)


@router.delete("/buildings/{building_id}", status_code=204, dependencies=[Depends(sensitive_limit)])
def delete_building(building_id: uuid.UUID, body: DeleteBuildingIn, user: CurrentUser, db: Db) -> None:
    """The manager closes the building; see service.delete_building for what stays."""
    service.delete_building(db, user, building_id, body.password)
