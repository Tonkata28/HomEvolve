from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session as DbSession

from app.auth.router import CurrentUser
from app.db import get_db
from app.feed import service
from app.feed.schemas import UpdateOut

router = APIRouter(tags=["buildings"])
Db = Annotated[DbSession, Depends(get_db)]


@router.get("/my-buildings/updates")
def updates(user: CurrentUser, db: Db) -> list[UpdateOut]:
    """„Актуално“ on „Моите сгради“: fees to pay, polls to vote in, meetings, fresh announcements."""
    return service.updates(db, user)
