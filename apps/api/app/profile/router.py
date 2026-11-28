"""HTTP endpoints of /api/profile. Each one only reads the request and calls the service."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session as DbSession

from app.auth.router import CurrentUser
from app.db import get_db
from app.mail.service import MailService, get_mail
from app.profile import service
from app.profile.schemas import (
    ChallengeOut,
    ChangeIn,
    ConfirmIn,
    ConfirmOut,
    LanguageIn,
    PasswordIn,
    PhoneIn,
    Preferences,
    ProfileOut,
)
from app.rate_limit import sensitive_limit

router = APIRouter(prefix="/profile", tags=["profile"])

Db = Annotated[DbSession, Depends(get_db)]
Mail = Annotated[MailService, Depends(get_mail)]
# Stricter limit for endpoints that accept passwords or codes, or send e-mail.
SENSITIVE = [Depends(sensitive_limit)]


@router.get("")
def profile(user: CurrentUser, db: Db) -> ProfileOut:
    return service.get_profile(db, user)


@router.put("/language", status_code=204)
def set_language(body: LanguageIn, user: CurrentUser, db: Db) -> None:
    service.set_language(db, user, body.language)


@router.put("/phone", status_code=204, dependencies=SENSITIVE)
def set_phone(body: PhoneIn, user: CurrentUser, db: Db) -> None:
    service.set_phone(db, user, body)


@router.post("/changes", dependencies=SENSITIVE)
def request_change(body: ChangeIn, user: CurrentUser, db: Db, mail: Mail) -> ChallengeOut:
    return service.request_change(db, mail, user, body)


@router.post("/changes/{change_id}/resend", dependencies=SENSITIVE)
def resend_code(change_id: uuid.UUID, user: CurrentUser, db: Db, mail: Mail) -> ChallengeOut:
    return service.resend_code(db, mail, user, change_id)


@router.post("/changes/{change_id}/confirm", dependencies=SENSITIVE)
def confirm_change(
    change_id: uuid.UUID, body: ConfirmIn, user: CurrentUser, db: Db, mail: Mail
) -> ConfirmOut:
    return service.confirm_change(db, mail, user, change_id, body.code)


@router.post("/password", status_code=204, dependencies=SENSITIVE)
def change_password(body: PasswordIn, user: CurrentUser, db: Db, mail: Mail) -> None:
    service.change_password(db, mail, user, body)


@router.get("/notifications/{building_id}")
def notifications(building_id: uuid.UUID, user: CurrentUser, db: Db) -> Preferences:
    return service.get_preferences(db, user, building_id)


@router.put("/notifications/{building_id}")
def save_notifications(building_id: uuid.UUID, body: Preferences, user: CurrentUser, db: Db) -> Preferences:
    return service.save_preferences(db, user, building_id, body)
