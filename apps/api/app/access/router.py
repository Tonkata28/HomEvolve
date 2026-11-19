"""HTTP endpoints for unlocking an entrance from the app. Each one only calls the service.

The controllers do not use these; they have their own line (see device_link.py).
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session as DbSession

from app.access import service
from app.access.schemas import AccessOut, UnlockIn, UnlockOut
from app.auth.router import CurrentUser
from app.db import get_db

router = APIRouter(tags=["access"])

Db = Annotated[DbSession, Depends(get_db)]


@router.get("/buildings/{building_id}/access")
def entrances(building_id: uuid.UUID, user: CurrentUser, db: Db) -> AccessOut:
    return service.entrances(db, user, building_id)


@router.post("/entrances/{entrance_id}/unlock", status_code=201)
def unlock(entrance_id: uuid.UUID, body: UnlockIn, user: CurrentUser, db: Db) -> UnlockOut:
    return service.unlock(db, user, entrance_id, body.client_id)


@router.get("/access/requests/{request_id}")
def request_status(request_id: uuid.UUID, user: CurrentUser, db: Db) -> UnlockOut:
    return service.request_status(db, user, request_id)
