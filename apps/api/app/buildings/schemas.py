"""Request and response shapes for buildings and joining."""

import re
import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BeforeValidator, Field

from app.auth.schemas import CamelModel, _fail
from app.buildings.models import JoinRole, RequestStatus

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
    full_name: str
    email: str
    building_name: str
    entrance: str
    unit: str
    role: JoinRole
    created_at: datetime
