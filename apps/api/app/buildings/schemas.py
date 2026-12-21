"""Request and response shapes for buildings and joining."""

import re
import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BeforeValidator, Field

from app.auth.schemas import CamelModel, Email, _fail, _require_text
from app.buildings.models import JoinRole, ManagementMode, RequestStatus, SupportCategory

JOIN_CODE_LENGTH = 8
# No 0/O, 1/I/L: codes are read aloud and typed from paper.
JOIN_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def _require_code(value: object) -> object:
    if not isinstance(value, str):
        raise _fail("Въведи кода")
    return value


def _check_code(value: str) -> str:
    # People type codes with spaces or in lower case; both are fine.
    value = re.sub(r"\s+", "", value).upper()
    if not value:
        raise _fail("Въведи кода")
    if len(value) > 32:
        raise _fail("Кодът е твърде дълъг")
    return value


JoinCode = Annotated[str, BeforeValidator(_require_code), AfterValidator(_check_code)]


class LookupIn(CamelModel):
    code: JoinCode


class UnitOut(CamelModel):
    id: uuid.UUID
    number: str
    floor: int


class EntranceOut(CamelModel):
    id: uuid.UUID
    name: str
    units: list[UnitOut]


class BuildingCardOut(CamelModel):
    id: uuid.UUID
    name: str
    address: str
    city: str
    photo_url: str | None


class LookupOut(CamelModel):
    """What a code reveals: the building and its apartments, never who lives there."""

    building: BuildingCardOut
    entrances: list[EntranceOut]


class JoinRequestIn(CamelModel):
    code: JoinCode
    role: JoinRole
    # An owner may ask for several units at once; a tenant asks for one.
    unit_ids: Annotated[list[uuid.UUID], Field(min_length=1, max_length=10)]


class AddUnitsIn(CamelModel):
    """„Добави обект“: the same as a join request, without the code (the person is in the building)."""

    role: JoinRole
    unit_ids: Annotated[list[uuid.UUID], Field(min_length=1, max_length=10)]


class RoleOut(CamelModel):
    """One reason the person belongs to a building."""

    kind: Literal["MANAGER", "OWNER", "TENANT", "RESIDENT"]
    # None for a manager of the whole building.
    entrance: str | None
    unit: str | None


class MyBuildingOut(BuildingCardOut):
    roles: list[RoleOut]


class MyRequestOut(CamelModel):
    id: uuid.UUID
    building: BuildingCardOut
    entrance: str
    unit: str
    role: JoinRole
    status: RequestStatus
    created_at: datetime


class OverviewOut(CamelModel):
    buildings: list[MyBuildingOut]
    requests: list[MyRequestOut]


class IncomingRequestOut(CamelModel):
    """A request the signed-in person may approve or reject."""

    id: uuid.UUID
    building_id: uuid.UUID
    full_name: str
    email: str
    building_name: str
    entrance: str
    unit: str
    role: JoinRole
    created_at: datetime
    # Owners of the unit in the house book who have no account, so the manager can compare names.
    house_book_owners: list[str]
    # The requester's name is one of them: approving links the account to that owner.
    matches_house_book: bool


# ── creating a building (Figma row 3) ──


def _text(minimum: int, maximum: int, required: str, too_long: str):
    def check(value: str) -> str:
        value = value.strip()
        if len(value) < minimum:
            raise _fail(required)
        if len(value) > maximum:
            raise _fail(too_long)
        return value

    return AfterValidator(check)


def _check_postal_code(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    value = value.strip()
    if not re.fullmatch(r"\d{4}", value):
        raise _fail("Пощенският код е 4 цифри")
    return value


def normalize_iban(value: str) -> str:
    return re.sub(r"\s+", "", value).upper()


def iban_is_valid(iban: str) -> bool:
    """The international check: move the first four characters to the end, turn letters into
    numbers (A=10 … Z=35) and the result divided by 97 must leave 1. Catches almost every typo."""
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", iban):
        return False
    rearranged = iban[4:] + iban[:4]
    digits = "".join(str(int(char, 36)) for char in rearranged)
    return int(digits) % 97 == 1


def _check_iban(value: str) -> str:
    value = normalize_iban(value)
    if not value:
        raise _fail("Въведи IBAN")
    if not iban_is_valid(value):
        raise _fail("Невалиден IBAN")
    return value


class UnitIn(CamelModel):
    number: Annotated[str, _text(1, 10, "Въведи номер", "Номерът е твърде дълъг")]
    floor: Annotated[int, Field(ge=-5, le=200)]
    # From the house book; owners may never register. Co-owners are separate people.
    owners: Annotated[
        list[Annotated[str, _text(2, 120, "Въведи име", "Името е твърде дълго")]], Field(max_length=10)
    ] = []


class EntranceIn(CamelModel):
    name: Annotated[str, _text(1, 10, "Въведи име на входа", "Твърде дълго име")]
    floors: Annotated[int, Field(ge=1, le=100)]
    units: Annotated[list[UnitIn], Field(min_length=1, max_length=500)]


class BankAccountIn(CamelModel):
    holder: Annotated[
        str, _require_text("Въведи титуляря"), _text(2, 140, "Въведи титуляря", "Името е твърде дълго")
    ]
    iban: Annotated[str, _require_text("Въведи IBAN"), AfterValidator(_check_iban)]
    bank_name: Annotated[str, _require_text("Въведи банката"), _text(2, 80, "Въведи банката", "Твърде дълго")]


class MyUnitIn(CamelModel):
    entrance: str
    number: str


class CreateBuildingIn(CamelModel):
    name: Annotated[
        str,
        _require_text("Въведи име на сградата"),
        _text(2, 120, "Въведи име на сградата", "Името е твърде дълго"),
    ]
    city: Annotated[
        str, _require_text("Въведи град или село"), _text(2, 80, "Въведи град или село", "Твърде дълго")
    ]
    address: Annotated[
        str, _require_text("Въведи улица и номер"), _text(2, 160, "Въведи улица и номер", "Твърде дълго")
    ]
    postal_code: Annotated[str | None, AfterValidator(_check_postal_code)] = None
    # One of the 28 regions (app/providers/regions.py). Left out: worked out from the town.
    region: str | None = None
    management_mode: ManagementMode
    entrances: Annotated[list[EntranceIn], Field(min_length=1, max_length=20)]
    # Entrances the creator manages. Ignored when the whole building is managed together.
    managed_entrances: list[str] = []
    my_unit: MyUnitIn | None = None
    bank_account: BankAccountIn


class CreatedEntranceOut(CamelModel):
    condominium_id: uuid.UUID
    name: str
    join_code: str
    managed_by_me: bool


class CreatedBuildingOut(CamelModel):
    building_id: uuid.UUID
    name: str
    management_mode: ManagementMode
    # One row per entrance; when managed together, one row for the whole building.
    entrances: list[CreatedEntranceOut]


class InviteOut(CamelModel):
    url: str
    expires_at: datetime


class InviteInfoOut(CamelModel):
    building: BuildingCardOut
    entrances: list[str]


# ── building home (Figma row 4) ──


class ManagedEntranceOut(CamelModel):
    """One entrance as the management screens show it (Входове и управители, 745:2579)."""

    name: str
    status: str  # ACTIVE / AWAITING_MANAGER / DISPUTED
    managed_by_me: bool
    unit_count: int
    join_code: str | None  # only for entrances I manage
    condominium_id: uuid.UUID


class BankAccountOut(CamelModel):
    holder: str
    iban_last4: str
    bank_name: str


class ManagementOut(CamelModel):
    pending_requests: int
    # Owners from the house book who have not registered yet.
    unconfirmed_owners: int
    owners: int
    entrances: list[ManagedEntranceOut]
    bank_account: BankAccountOut | None


class BuildingHomeOut(CamelModel):
    building: BuildingCardOut
    management_mode: ManagementMode
    roles: list[RoleOut]
    # Present only for someone who manages at least one entrance here.
    management: ManagementOut | None


# ── the "Сграда" section (Figma row 5) ──

UnitRelation = Literal["OWNER", "TENANT", "RESIDENT"]


class MyUnitOut(CamelModel):
    id: uuid.UUID
    number: str
    floor: int
    purpose: str | None = None
    area_m2: float | None = None
    ideal_parts: float | None = None
    entrance: str
    relation: UnitRelation


class PendingUnitOut(CamelModel):
    request_id: uuid.UUID
    number: str
    entrance: str
    role: str


class MyUnitsOut(CamelModel):
    units: list[MyUnitOut]
    pending: list[PendingUnitOut]
    unit_count: int


class UnitPersonOut(CamelModel):
    name: str
    me: bool
    has_account: bool
    since: date
    # An owner who lets the flat does not live there; everyone else listed here does.
    lives_here: bool = True


class UnitDetailOut(CamelModel):
    id: uuid.UUID
    number: str
    floor: int
    purpose: str | None = None
    area_m2: float | None = None
    ideal_parts: float | None = None
    entrance: str
    owners: list[UnitPersonOut]
    household: list[UnitPersonOut]
    tenants: list[UnitPersonOut]
    is_owner: bool
    # The manager of the entrance: may invite the owner from the house book.
    can_manage: bool
    # For an owner (to invite a tenant or family) and for the manager (to invite the owner):
    # the person asks to join with this code and the request comes back for approval.
    join_code: str | None


class AboutEntranceOut(CamelModel):
    name: str
    units: int
    floors: int
    area_m2: float  # sum of the built-up areas entered so far (0 when none)
    ideal_parts: float  # sum of the ideal parts entered so far


class ManagerOut(CamelModel):
    # Opens their contact card; None for a manager from the house book without an account.
    user_id: uuid.UUID | None
    name: str
    entrances: list[str]  # empty when one condominium manages the whole building


class AboutOut(CamelModel):
    name: str
    address: str
    city: str
    photo_url: str | None = None
    can_manage: bool = False  # may change the building's photo
    entrance_count: int
    floor_count: int
    unit_count: int
    entrances: list[AboutEntranceOut]
    managers: list[ManagerOut]


class RegisterUnitOut(CamelModel):
    id: uuid.UUID
    number: str
    floor: int
    entrance: str
    owners: list[str]
    confirmed_owners: int
    needs_check: bool  # nobody owns it in the house book
    ideal_parts: float | None = None
    condominium_id: uuid.UUID | None = None


class RegisterOut(CamelModel):
    units: list[RegisterUnitOut]
    # Sum of the ideal parts entered, per condominium label ("Вход Б" or the building): should be 100.
    ideal_parts_totals: dict[str, float] = {}


UnitPurpose = Literal["APARTMENT", "STUDIO", "OFFICE", "SHOP", "GARAGE", "STORAGE", "OTHER"]


class UnitBookIn(CamelModel):
    """What the manager copies from the book of the condominium. Empty = not known yet."""

    purpose: UnitPurpose | None = None
    area_m2: float | None = Field(default=None, gt=0, le=100000)
    ideal_parts: float | None = Field(default=None, gt=0, le=100)
    reason: str | None = Field(default=None, max_length=300)


class DeleteBuildingIn(CamelModel):
    password: str = Field(min_length=1, max_length=128)


# ── registers of the manager: people, devices; support contacts for everyone ──


class BuildingPersonOut(CamelModel):
    """One link between a person and a unit; a person with two apartments appears twice."""

    name: str
    user_id: uuid.UUID | None  # None: from the house book, no account yet
    relation: Literal["OWNER", "RESIDENT", "TENANT"]
    unit_id: uuid.UUID
    unit: str
    entrance: str


class BuildingPeopleOut(CamelModel):
    people: list[BuildingPersonOut]


class DeviceOut(CamelModel):
    id: uuid.UUID
    name: str
    entrance: str
    online: bool
    allowed: int  # people with an account who may open this entrance now


class DevicesOut(CamelModel):
    devices: list[DeviceOut]
    entrances_without_device: list[str]


def _clean_phone(value: str | None) -> str | None:
    if value is None:
        return None
    value = re.sub(r"[\s()\-]", "", value)
    if not value:
        return None
    if not re.fullmatch(r"\+?[0-9]{3,15}", value):
        raise _fail("Въведи телефон само с цифри, напр. 0888123456 или 112")
    return value


Reason = Annotated[str | None, Field(default=None, max_length=300)]


class SupportContactIn(CamelModel):
    category: SupportCategory
    name: Annotated[str, _require_text("Въведи име"), Field(min_length=1, max_length=80)]
    note: str = Field(default="", max_length=160)
    phone: Annotated[str | None, AfterValidator(_clean_phone)] = Field(default=None, max_length=32)
    reason: Reason = None  # "основание" for the history, optional


class SupportContactOut(CamelModel):
    id: uuid.UUID
    category: SupportCategory
    name: str
    note: str
    phone: str | None


class SupportContactsOut(CamelModel):
    contacts: list[SupportContactOut]
    can_edit: bool  # a manager of the building


class DecisionIn(CamelModel):
    """Approving or rejecting a join request; the body itself is optional."""

    reason: Reason = None


class ChangeOut(CamelModel):
    id: uuid.UUID
    action: str
    subject: str
    author: str
    reason: str | None
    at: datetime


class HistoryOut(CamelModel):
    changes: list[ChangeOut]


# ── the dossier of a unit: the rest of the house book (ЗУЕС чл. 7, ал. 2, т. 4-7 и ал. 6) ──


def _month(value: str) -> date:
    """'2019-04' → 1 April 2019. Only month and year are kept."""
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", value):
        raise _fail("Въведи месец и година")
    year, month = int(value[:4]), int(value[5:])
    if year < 1900:
        raise _fail("Въведи месец и година")
    return date(year, month, 1)


Month = Annotated[date, BeforeValidator(_month)]
UnitUsageName = Literal["LIVED_IN", "EMPTY", "SHORT_STAY", "BUSINESS"]
AnimalKindName = Literal["DOG", "CAT", "OTHER"]
Reason = Annotated[str | None, Field(default=None, max_length=300)]


class DossierPersonOut(CamelModel):
    id: uuid.UUID
    name: str
    relation: Literal["OWNER", "RESIDENT", "TENANT"]
    has_account: bool
    me: bool
    since: date
    birth_month: str | None  # "2019-04"; None = not entered yet (counted as an adult)
    under_six: bool
    lives_here: bool  # an owner who rents the flat out: False
    kind: Literal["PERSON", "COMPANY"] = "PERSON"
    eik: str | None = None
    email: str | None = None
    representative: str | None = None  # for a company: who acts for it


class AnimalOut(CamelModel):
    id: uuid.UUID
    kind: AnimalKindName
    name: str | None
    passport: str | None


class AbsenceOut(CamelModel):
    id: uuid.UUID
    person_id: uuid.UUID
    person: str
    from_month: str
    to_month: str


class DossierOut(CamelModel):
    unit_id: uuid.UUID
    usage: UnitUsageName
    usage_multiplier: float | None
    agreements: str | None
    people: list[DossierPersonOut]
    animals: list[AnimalOut]
    absences: list[AbsenceOut]
    # How many count when a fee is split by people this month, and with the animals (чл. 51).
    counted_people: float
    counted_with_animals: float
    can_edit: bool
    can_manage: bool = False  # the manager: may add a company owner and its representative


class HouseholdIn(CamelModel):
    full_name: Annotated[str, _require_text("Въведи име"), Field(min_length=2, max_length=120)]
    birth_month: Month  # required: children under 6 do not pay (чл. 51, ал. 2)
    relation: Literal["RESIDENT", "TENANT"] = "RESIDENT"
    reason: Reason = None


class PersonBookIn(CamelModel):
    birth_month: Month | None = None
    lives_here: bool | None = None  # only for owners
    reason: Reason = None


class AnimalIn(CamelModel):
    kind: AnimalKindName
    name: str | None = Field(default=None, max_length=60)
    passport: str | None = Field(default=None, max_length=40)
    reason: Reason = None


class AbsenceIn(CamelModel):
    person_id: uuid.UUID
    from_month: Month
    to_month: Month
    reason: Reason = None


class UsageIn(CamelModel):
    usage: UnitUsageName
    # ЗУЕС чл. 51, ал. 5: three to five times, by a reasoned decision of the general meeting.
    usage_multiplier: float | None = Field(default=None, ge=3, le=5)
    agreements: str | None = Field(default=None, max_length=1000)
    reason: Reason = None


def _eik(value: object) -> str:
    """ЕИК/БУЛСТАТ: 9 digits, or 13 for a branch."""
    text = "".join(str(value or "").split())
    if not re.fullmatch(r"\d{9}|\d{13}", text):
        raise _fail("ЕИК е 9 или 13 цифри")
    return text


class CompanyIn(CamelModel):
    """A company that owns the unit: what the house book holds (чл. 7, ал. 2, т. 3)."""

    name: Annotated[str, _require_text("Въведи наименование"), Field(min_length=2, max_length=160)]
    eik: Annotated[str, BeforeValidator(_eik)]
    email: Email | None = None
    # The account of the company's manager or of the person it authorised (чл. 14, ал. 2).
    representative_email: Email | None = None
    reason: Reason = None


class RepresentativeIn(CamelModel):
    email: Email | None = None  # None: nobody acts for the company in the app
    reason: Reason = None
