"""HTTP endpoints of push notifications. Each one only calls the service."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session as DbSession

from app.auth.router import CurrentUser
from app.db import get_db
from app.push import service
from app.push.schemas import PushConfig, PushPreferences, SubscriptionIn, SubscriptionRemove

router = APIRouter(prefix="/push", tags=["push"])

Db = Annotated[DbSession, Depends(get_db)]


@router.get("/config")
def push_config() -> PushConfig:
    return service.config()


@router.get("/preferences")
def preferences(user: CurrentUser, db: Db) -> PushPreferences:
    return service.get_preferences(db, user)


@router.put("/preferences")
def save_preferences(body: PushPreferences, user: CurrentUser, db: Db) -> PushPreferences:
    return service.save_preferences(db, user, body)


@router.post("/subscriptions", status_code=204)
def subscribe(body: SubscriptionIn, user: CurrentUser, db: Db) -> None:
    service.subscribe(db, user, body)


@router.post("/subscriptions/remove", status_code=204)
def unsubscribe(body: SubscriptionRemove, user: CurrentUser, db: Db) -> None:
    service.unsubscribe(db, user, body.address)
