"""Authenticated, server-verified profile updates. No codes or passwords in API responses."""

import logging
import re
import uuid
from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import Field, field_validator
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.models import Session as LoginSession
from app.auth.models import User
from app.auth.passwords import hash_password, verify_password
from app.auth.router import CurrentUser
from app.auth.schemas import CamelModel, Email, FilledPassword, NewPassword
from app.auth.tokens import hmac_sha256, random_digits, safe_equal, sha256
from app.buildings.models import Person
from app.buildings.service import overview
from app.config import get_settings
from app.db import get_db, utcnow
from app.errors import ApiError, ErrorCode
from app.mail.service import OutgoingMail, get_mail
from app.profile.models import NotificationPreference, ProfileChange
from app.rate_limit import sensitive_limit

router = APIRouter(prefix="/profile", tags=["profile"])
Db = Annotated[Session, Depends(get_db)]
logger = logging.getLogger("homevolve.profile")
# Tests inspect this in-memory transport. It is never exposed by an HTTP endpoint.
sms_outbox: list[tuple[str, str]] = []


class ChangeIn(CamelModel):
    kind: Literal["name", "email", "phone"]
    value: str = Field(min_length=1, max_length=254)
    password: FilledPassword


class ConfirmIn(CamelModel):
    code: str = Field(pattern=r"^[0-9]{6}$")


class PasswordIn(CamelModel):
    current_password: FilledPassword
    new_password: NewPassword
    repeat_password: str


class Preferences(CamelModel):
    chat: bool = True
    polls: bool = True
    meetings: bool = True
    issues: bool = True
    finance: bool = True
    important: Literal[True] = True
    mute_chat: bool = False

    @field_validator("chat", "polls", "meetings", "issues", "finance", "mute_chat", mode="before")
    @classmethod
    def boolean_only(cls, value):
        if not isinstance(value, bool):
            raise ValueError("Избери включено или изключено")
        return value


def lock_user(db, user):
    return db.scalar(
        select(User).where(User.id == user.id).with_for_update().execution_options(populate_existing=True)
    )


def require_password(user, password):
    if not verify_password(user.password_hash, password):
        raise ApiError.invalid_credentials()


def code_hash(record, code):
    return hmac_sha256(
        f"profile:{record.id}:{record.user_id}:{record.kind}:{record.value}:{code}", get_settings().jwt_secret
    )


def masked(target):
    if "@" in target:
        name, domain = target.split("@", 1)
        return name[:2] + "***@" + domain
    return target[:4] + " *** " + target[-3:]


def send_code(record, code):
    settings = get_settings()
    if record.kind == "phone":
        # SMS is deliberately test-only until a provider is configured. Never silently succeed in production.
        if settings.app_env == "production":
            raise ApiError(503, ErrorCode.INTERNAL, "SMS delivery is not configured")
        if settings.app_env == "test":
            sms_outbox.append((record.target, code))
        else:
            logger.warning("TEST SMS (not sent) to %s: %s", record.target, code)
    else:
        # Existing dev mail transport logs undelivered messages explicitly. Production needs configured mail.
        mail = OutgoingMail(
            record.target,
            "Код за промяна в HomEvolve",
            f"Код: {code}\nВалиден е 10 минути.",
            f"<p>Код: <strong>{code}</strong></p><p>Валиден е 10 минути.</p>",
        )
        get_mail().send(mail, strict=True)


def challenge_out(record):
    return {
        "id": str(record.id),
        "kind": record.kind,
        "target": masked(record.target),
        "expiresAt": record.expires_at.isoformat() + "Z",
        "resendAt": (record.created_at + timedelta(seconds=60)).isoformat() + "Z",
        "testDelivery": get_settings().app_env != "production",
    }


@router.get("")
def profile(user: CurrentUser, db: Db):
    return {
        "fullName": user.full_name,
        "email": user.email,
        "phone": user.phone,
        "phoneVerified": user.phone_verified_at is not None,
        "passwordChangedAt": user.password_changed_at,
        "buildings": overview(db, user).buildings,
    }


@router.post("/changes", dependencies=[Depends(sensitive_limit)])
def request_change(body: ChangeIn, user: CurrentUser, db: Db):
    user = lock_user(db, user)
    require_password(user, body.password)
    value = body.value.strip()
    if body.kind == "email":
        # Reuse the registration email validator.
        from pydantic import TypeAdapter

        try:
            value = TypeAdapter(Email).validate_python(value)
        except ValueError:
            raise ApiError(
                400, ErrorCode.VALIDATION_FAILED, "Invalid email", {"value": "Невалиден имейл"}
            ) from None
        if value == user.email or db.scalar(select(User.id).where(User.email == value)):
            raise ApiError(409, ErrorCode.EMAIL_TAKEN, "Email already used")
        target = value
    elif body.kind == "phone":
        value = re.sub(r"[\s()\-]", "", value)
        if value.startswith("00"):
            value = "+" + value[2:]
        if not re.fullmatch(r"\+[1-9][0-9]{7,14}", value):
            raise ApiError(
                400,
                ErrorCode.VALIDATION_FAILED,
                "Invalid phone",
                {"value": "Въведи номер с международен код, напр. +359888123456"},
            )
        target = value
    else:
        if not 2 <= len(value) <= 120:
            raise ApiError(
                400,
                ErrorCode.VALIDATION_FAILED,
                "Invalid name",
                {"value": "Въведи име между 2 и 120 символа"},
            )
        if user.email_verified_at is None:
            raise ApiError(403, ErrorCode.EMAIL_NOT_VERIFIED, "Verify your email first")
        target = user.email
    latest = db.scalar(
        select(ProfileChange)
        .where(ProfileChange.user_id == user.id)
        .order_by(ProfileChange.created_at.desc())
    )
    if latest and latest.created_at > utcnow() - timedelta(seconds=60):
        raise ApiError(429, ErrorCode.RATE_LIMITED, "Wait before sending again")
    db.execute(
        update(ProfileChange)
        .where(ProfileChange.user_id == user.id, ProfileChange.used_at.is_(None))
        .values(used_at=utcnow())
    )
    record = ProfileChange(
        user_id=user.id,
        kind=body.kind,
        value=value,
        target=target,
        credential_hash=sha256(user.password_hash),
        code_hash="",
        expires_at=utcnow() + timedelta(minutes=10),
    )
    db.add(record)
    db.flush()
    code = random_digits(6)
    record.code_hash = code_hash(record, code)
    try:
        send_code(record, code)
    except Exception:
        db.rollback()
        raise ApiError(503, ErrorCode.INTERNAL, "Could not deliver verification code") from None
    db.commit()
    return challenge_out(record)


@router.post("/changes/{change_id}/resend", dependencies=[Depends(sensitive_limit)])
def resend(change_id: uuid.UUID, user: CurrentUser, db: Db):
    user = lock_user(db, user)
    record = db.scalar(
        select(ProfileChange)
        .where(ProfileChange.id == change_id, ProfileChange.user_id == user.id)
        .with_for_update()
    )
    if (
        not record
        or record.used_at
        or record.expires_at < utcnow()
        or record.attempts >= 5
        or record.credential_hash != sha256(user.password_hash)
    ):
        raise ApiError.token_invalid()
    if record.created_at > utcnow() - timedelta(seconds=60):
        raise ApiError(429, ErrorCode.RATE_LIMITED, "Wait before sending again")
    code = random_digits(6)
    record.code_hash = code_hash(record, code)
    record.created_at = utcnow()
    # Resending rotates the code but never extends the original authorization window.
    try:
        send_code(record, code)
    except Exception:
        db.rollback()
        raise ApiError(503, ErrorCode.INTERNAL, "Could not deliver verification code") from None
    db.commit()
    return challenge_out(record)


@router.post("/changes/{change_id}/confirm", dependencies=[Depends(sensitive_limit)])
def confirm(change_id: uuid.UUID, body: ConfirmIn, user: CurrentUser, db: Db):
    user = lock_user(db, user)
    record = db.scalar(
        select(ProfileChange)
        .where(ProfileChange.id == change_id, ProfileChange.user_id == user.id)
        .with_for_update()
    )
    if (
        not record
        or record.used_at
        or record.expires_at < utcnow()
        or record.attempts >= 5
        or record.credential_hash != sha256(user.password_hash)
    ):
        raise ApiError.token_invalid()
    if not safe_equal(record.code_hash, code_hash(record, body.code)):
        record.attempts += 1
        db.commit()
        raise ApiError.token_invalid()
    old_email = user.email
    try:
        if record.kind == "email":
            user.email = record.value
            user.email_verified_at = utcnow()
            db.execute(
                update(LoginSession).where(LoginSession.user_id == user.id).values(revoked_at=utcnow())
            )
        elif record.kind == "phone":
            user.phone = record.value
            user.phone_verified_at = utcnow()
        else:
            user.full_name = record.value
            db.execute(update(Person).where(Person.user_id == user.id).values(full_name=record.value))
        record.used_at = utcnow()
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ApiError(409, ErrorCode.EMAIL_TAKEN, "Email already used") from None
    if record.kind == "email":
        get_mail().send(
            OutgoingMail(
                old_email,
                "Имейлът ти в HomEvolve е променен",
                "Имейлът за вход беше променен. Ако не си ти, свържи се с поддръжката.",
                "<p>Имейлът за вход беше променен.</p>",
            )
        )
    return {"signInRequired": record.kind == "email"}


@router.post("/password", status_code=204, dependencies=[Depends(sensitive_limit)])
def password(body: PasswordIn, user: CurrentUser, db: Db):
    user = lock_user(db, user)
    require_password(user, body.current_password)
    if body.new_password != body.repeat_password or verify_password(user.password_hash, body.new_password):
        raise ApiError(
            400,
            ErrorCode.VALIDATION_FAILED,
            "Invalid new password",
            {"repeatPassword": "Паролите трябва да съвпадат и новата да е различна от текущата"},
        )
    user.password_hash = hash_password(body.new_password)
    user.password_changed_at = utcnow()
    db.execute(update(LoginSession).where(LoginSession.user_id == user.id).values(revoked_at=utcnow()))
    db.execute(
        update(ProfileChange)
        .where(ProfileChange.user_id == user.id, ProfileChange.used_at.is_(None))
        .values(used_at=utcnow())
    )
    db.commit()
    get_mail().send(
        OutgoingMail(
            user.email,
            "Паролата ти в HomEvolve е променена",
            "Паролата ти беше променена. Ако не си ти, свържи се с поддръжката.",
            "<p>Паролата ти беше променена.</p>",
        )
    )


def require_building(db, user, building_id):
    if not any(b.id == building_id for b in overview(db, user).buildings):
        raise ApiError(404, ErrorCode.NOT_FOUND, "Building not found")


@router.get("/notifications/{building_id}")
def notifications(building_id: uuid.UUID, user: CurrentUser, db: Db):
    require_building(db, user, building_id)
    record = db.scalar(
        select(NotificationPreference).where(
            NotificationPreference.user_id == user.id, NotificationPreference.building_id == building_id
        )
    )
    return Preferences.model_validate(record.settings if record else {}).model_dump(by_alias=True)


@router.put("/notifications/{building_id}")
def save_notifications(building_id: uuid.UUID, body: Preferences, user: CurrentUser, db: Db):
    require_building(db, user, building_id)
    lock_user(db, user)
    record = db.scalar(
        select(NotificationPreference).where(
            NotificationPreference.user_id == user.id, NotificationPreference.building_id == building_id
        )
    )
    if not record:
        record = NotificationPreference(user_id=user.id, building_id=building_id, settings={})
        db.add(record)
    record.settings = body.model_dump(by_alias=True)
    db.commit()
    return record.settings
