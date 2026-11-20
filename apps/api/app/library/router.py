"""HTTP endpoints of the documents hub and the offers. Each one only calls the service.

Files are uploaded with POST /condominiums/{id}/documents and opened with GET /documents/{id}
(app/cash/router.py); here they are only put on a shelf or attached to an offer.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session as DbSession

from app.auth.router import CurrentUser
from app.db import get_db
from app.library import service
from app.library.schemas import (
    ChooseIn,
    ItemOut,
    LibraryItemIn,
    LibraryOut,
    OfferIn,
    Shelf,
    TopicIn,
    TopicOut,
)

router = APIRouter(tags=["library"])

Db = Annotated[DbSession, Depends(get_db)]


@router.get("/buildings/{building_id}/library")
def library(building_id: uuid.UUID, user: CurrentUser, db: Db) -> LibraryOut:
    return service.library(db, user, building_id)


@router.get("/buildings/{building_id}/library/{shelf}")
def shelf(building_id: uuid.UUID, shelf: Shelf, user: CurrentUser, db: Db) -> list[ItemOut]:
    return service.shelf(db, user, building_id, shelf)


@router.post("/condominiums/{condominium_id}/library", status_code=201)
def add_item(condominium_id: uuid.UUID, body: LibraryItemIn, user: CurrentUser, db: Db) -> ItemOut:
    return service.add_item(db, user, condominium_id, body)


@router.delete("/library/{item_id}", status_code=204)
def remove_item(item_id: uuid.UUID, user: CurrentUser, db: Db) -> None:
    service.remove_item(db, user, item_id)


@router.get("/buildings/{building_id}/offers")
def topics(building_id: uuid.UUID, user: CurrentUser, db: Db) -> list[TopicOut]:
    return service.topics(db, user, building_id)


@router.post("/condominiums/{condominium_id}/offer-topics", status_code=201)
def create_topic(condominium_id: uuid.UUID, body: TopicIn, user: CurrentUser, db: Db) -> TopicOut:
    return service.create_topic(db, user, condominium_id, body)


@router.post("/offer-topics/{topic_id}/offers", status_code=201)
def add_offer(topic_id: uuid.UUID, body: OfferIn, user: CurrentUser, db: Db) -> TopicOut:
    return service.add_offer(db, user, topic_id, body)


@router.post("/offers/{offer_id}/choose")
def choose(offer_id: uuid.UUID, body: ChooseIn, user: CurrentUser, db: Db) -> TopicOut:
    return service.choose(db, user, offer_id, body)


@router.delete("/offers/{offer_id}", status_code=204)
def remove_offer(offer_id: uuid.UUID, user: CurrentUser, db: Db) -> None:
    service.remove_offer(db, user, offer_id)
