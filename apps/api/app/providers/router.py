"""HTTP endpoints of „Услуги“. Each one only calls the service."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session as DbSession

from app.auth.router import CurrentUser
from app.db import get_db
from app.providers import service
from app.providers.categories import Category
from app.providers.schemas import (
    GoogleOut,
    PlaceDetailsOut,
    PlacesOut,
    ProviderOut,
    RecommendIn,
    RegionIn,
    ReviewIn,
    ServicesHomeOut,
)

router = APIRouter(tags=["services"])

Db = Annotated[DbSession, Depends(get_db)]


@router.get("/places")
def places() -> PlacesOut:
    """The 28 regions and the known towns, for the building form and the region picker."""
    return service.places()


@router.get("/buildings/{building_id}/services")
def home(building_id: uuid.UUID, user: CurrentUser, db: Db) -> ServicesHomeOut:
    return service.home(db, user, building_id)


@router.put("/buildings/{building_id}/region")
def set_region(building_id: uuid.UUID, body: RegionIn, user: CurrentUser, db: Db) -> ServicesHomeOut:
    return service.set_region(db, user, building_id, body)


@router.get("/buildings/{building_id}/services/{category}")
def providers(building_id: uuid.UUID, category: Category, user: CurrentUser, db: Db) -> list[ProviderOut]:
    return service.providers(db, user, building_id, category)


@router.get("/buildings/{building_id}/services/{category}/google")
def google_places(building_id: uuid.UUID, category: Category, user: CurrentUser, db: Db) -> GoogleOut:
    return service.google_places(db, user, building_id, category)


@router.get("/buildings/{building_id}/google-places/{place_id}")
def place_details(building_id: uuid.UUID, place_id: str, user: CurrentUser, db: Db) -> PlaceDetailsOut:
    """One firm from Google Maps, opened: hours, reviews, phone and website."""
    return service.place_details(db, user, building_id, place_id)


@router.post("/buildings/{building_id}/services/{category}/recommendations", status_code=201)
def recommend(
    building_id: uuid.UUID, category: Category, body: RecommendIn, user: CurrentUser, db: Db
) -> ProviderOut:
    return service.recommend(db, user, building_id, category, body)


@router.post("/buildings/{building_id}/service-providers/{provider_id}/reviews")
def review(
    building_id: uuid.UUID, provider_id: uuid.UUID, body: ReviewIn, user: CurrentUser, db: Db
) -> ProviderOut:
    return service.review(db, user, provider_id, building_id, body)


@router.delete("/service-providers/{provider_id}", status_code=204)
def remove(provider_id: uuid.UUID, user: CurrentUser, db: Db) -> None:
    service.remove(db, user, provider_id)
