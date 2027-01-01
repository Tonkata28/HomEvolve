"""Request and response shapes of „Услуги“."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, Field

from app.auth.schemas import CamelModel, _fail, _require_text
from app.buildings.schemas import _clean_phone, _text
from app.providers.categories import Category
from app.providers.regions import is_region


def _check_region(value: str) -> str:
    if not is_region(value):
        raise _fail("Избери област")
    return value


Region = Annotated[str, AfterValidator(_check_region)]
Phone = Annotated[str, _require_text("Въведи телефон"), AfterValidator(_clean_phone)]
Name = Annotated[str, _require_text("Въведи име"), _text(2, 100, "Въведи име", "Твърде дълго")]
Rating = Annotated[int, Field(ge=1, le=5)]


class RegionOut(CamelModel):
    code: str
    name: str


class TownOut(CamelModel):
    name: str
    region: str


class PlacesOut(CamelModel):
    regions: list[RegionOut]
    towns: list[TownOut]


class ServicesHomeOut(CamelModel):
    """The start of „Услуги“ for one building."""

    city: str
    region: str | None
    region_name: str | None
    can_set_region: bool  # a manager of the building, when its region is not known
    counts: dict[str, int]  # neighbours' recommendations per category


class RegionIn(CamelModel):
    region: Region


class ReviewOut(CamelModel):
    author_name: str
    rating: int
    comment: str
    created_at: datetime
    mine: bool


class ProviderOut(CamelModel):
    id: uuid.UUID
    category: Category
    name: str
    phone: str
    description: str
    rating: float | None
    rating_count: int
    reviews: list[ReviewOut]
    from_my_building: bool
    can_remove: bool
    created_at: datetime


class GooglePlaceOut(CamelModel):
    id: str
    name: str
    address: str | None
    phone: str | None
    rating: float | None
    rating_count: int
    maps_url: str | None
    website: str | None


class PlaceReviewOut(CamelModel):
    author_name: str
    author_url: str | None  # the reviewer's Google Maps profile: shown as required by Google
    rating: int
    text: str
    when: str | None  # "преди 2 месеца", as Google words it


class PlaceDetailsOut(CamelModel):
    """One firm from Google Maps, opened. Asked from Google each time, never stored."""

    status: Literal["OK", "SAMPLE", "OFF", "ERROR", "LIMIT"]
    id: str
    name: str
    kind: str | None  # "Водопроводчик", Google's name for the type of business
    summary: str | None
    address: str | None
    phone: str | None
    website: str | None
    maps_url: str | None
    rating: float | None
    rating_count: int
    open_now: bool | None
    hours: list[str]  # "понеделник: 08:00 – 18:00", one line per day
    reviews: list[PlaceReviewOut]


class GoogleOut(CamelModel):
    status: Literal["OK", "SAMPLE", "OFF", "ERROR", "LIMIT", "NO_TOWN"]
    places: list[GooglePlaceOut]


class RecommendIn(CamelModel):
    name: Name
    phone: Phone
    note: str = Field(default="", max_length=300)
    rating: Rating
    comment: str = Field(default="", max_length=500)


class ReviewIn(CamelModel):
    rating: Rating
    comment: str = Field(default="", max_length=500)
