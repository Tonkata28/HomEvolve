"""HTTP endpoints of the bell. Each one only calls the service."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session as DbSession

from app.auth.router import CurrentUser
from app.db import get_db
from app.notifications import service
from app.notifications.schemas import NotificationsOut

router = APIRouter(tags=["notifications"])

Db = Annotated[DbSession, Depends(get_db)]


@router.get("/notifications")
def notifications(user: CurrentUser, db: Db) -> NotificationsOut:
    return service.my_notifications(db, user)


@router.post("/notifications/read-all", status_code=204)
def read_all(user: CurrentUser, db: Db) -> None:
    service.mark_all_read(db, user)


@router.post("/notifications/{notification_id}/read", status_code=204)
def read(notification_id: uuid.UUID, user: CurrentUser, db: Db) -> None:
    service.mark_read(db, user, notification_id)
