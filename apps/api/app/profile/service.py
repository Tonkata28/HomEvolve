"""Profile changes: name, e-mail, phone, password and notification preferences.

Name and e-mail change in two steps: the current password plus a 6-digit code sent by e-mail.
Until the code is confirmed the old value stays. The phone is only a contact, so the password
is enough for it.
"""

import smtplib
import uuid
from datetime import UTC, datetime, timedelta

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession

from app.auth import sessions
from app.auth.models import User
from app.auth.passwords import hash_password, verify_password
from app.auth.schemas import Email
from app.auth.tokens import hmac_sha256, random_digits, safe_equal, sha256
from app.buildings.models import Person
from app.buildings.service import overview
from app.config import get_settings
from app.db import utcnow
from app.errors import ApiError, ErrorCode
from app.mail.service import MailService
from app.mail.templates import email_changed_mail, password_changed_mail, profile_code_mail
from app.profile.models import NotificationPreference, ProfileChange
from app.profile.schemas import (
    CODE_LENGTH,
    ChallengeOut,
    ChangeIn,
    ConfirmOut,
    PasswordIn,
    PhoneIn,
    Preferences,
    ProfileOut,
)

CODE_TTL = timedelta(minutes=10)
RESEND_AFTER = timedelta(seconds=60)
MAX_ATTEMPTS = 5

_email = TypeAdapter(Email)  # the same e-mail check as at registration


def get_profile(db: DbSession, user: User) -> ProfileOut:
    return ProfileOut(
        full_name=user.full_name,
        email=user.email,
        phone=user.phone,
        photo_url=f"/images/{user.photo_id}" if user.photo_id else None,
        language=user.language,
        password_changed_at=_as_utc(user.password_changed_at),
        buildings=overview(db, user).buildings,
    )


def set_language(db: DbSession, user: User, language: str) -> None:
    """Only a preference: no password, the e-mails that follow are just in this language."""
    user = _lock_user(db, user)
    user.language = language
    db.commit()


def set_phone(db: DbSession, user: User, data: PhoneIn) -> None:
    user = _lock_user(db, user)
    _require_password(user, data.password)
    user.phone = data.phone
    db.commit()


def request_change(db: DbSession, mail: MailService, user: User, data: ChangeIn) -> ChallengeOut:
    """Saves a pending change and e-mails its code. Nothing on the profile changes yet."""
    user = _lock_user(db, user)
    _require_password(user, data.password)
    value, target = _new_value(db, user, data)

    latest = db.scalar(
        select(ProfileChange)
        .where(ProfileChange.user_id == user.id)
        .order_by(ProfileChange.created_at.desc())
    )
    if latest is not None and latest.created_at > utcnow() - RESEND_AFTER:
        raise ApiError(429, ErrorCode.RATE_LIMITED, "Wait before sending again")

    # Only one pending change at a time: a new request cancels the previous one.
    _cancel_pending(db, user.id)
    record = ProfileChange(
        user_id=user.id,
        kind=data.kind,
        value=value,
        target=target,
        # Ties the change to the current password: changing the password cancels it.
        credential_hash=sha256(user.password_hash),
        code_hash="",
        expires_at=utcnow() + CODE_TTL,
    )
    db.add(record)
    db.flush()  # gives the record its id, which is part of the code hash
    _send_new_code(db, mail, record, user.language)
    return _challenge_out(record)


def resend_code(db: DbSession, mail: MailService, user: User, change_id: uuid.UUID) -> ChallengeOut:
    """A fresh code for the same change. The 10-minute window is not extended."""
    user = _lock_user(db, user)
    record = _live_change(db, user, change_id)
    if record.created_at > utcnow() - RESEND_AFTER:
        raise ApiError(429, ErrorCode.RATE_LIMITED, "Wait before sending again")
    record.created_at = utcnow()
    _send_new_code(db, mail, record, user.language)
    return _challenge_out(record)


def confirm_change(
    db: DbSession, mail: MailService, user: User, change_id: uuid.UUID, code: str
) -> ConfirmOut:
    user = _lock_user(db, user)
    record = _live_change(db, user, change_id)
    if not safe_equal(record.code_hash, _code_hash(record, code)):
        # The wrong guess is saved before the error, otherwise the rollback would forget it.
        record.attempts += 1
        db.commit()
        raise ApiError.token_invalid()

    old_email = user.email
    if record.kind == "email":
        user.email = record.value
        user.email_verified_at = utcnow()  # the code reached the new address
    else:
        user.full_name = record.value
        # The same person in the buildings shows the new name too.
        db.execute(update(Person).where(Person.user_id == user.id).values(full_name=record.value))
    record.used_at = utcnow()
    try:
        db.commit()
    except IntegrityError:
        # Someone registered the address after the code was sent (the column is unique).
        db.rollback()
        raise ApiError(409, ErrorCode.EMAIL_TAKEN, "Email already used") from None

    if record.kind == "email":
        # Every device signs in again with the new address; the old one is told about it.
        sessions.revoke_all_for_user(db, user.id)
        mail.send(email_changed_mail(old_email, user.language))
    return ConfirmOut(sign_in_required=record.kind == "email")


def change_password(db: DbSession, mail: MailService, user: User, data: PasswordIn) -> None:
    user = _lock_user(db, user)
    _require_password(user, data.current_password)
    if data.new_password != data.repeat_password or verify_password(user.password_hash, data.new_password):
        raise ApiError(
            400,
            ErrorCode.VALIDATION_FAILED,
            "Invalid new password",
            {"repeatPassword": "Паролите трябва да съвпадат и новата да е различна от текущата"},
        )
    user.password_hash = hash_password(data.new_password)
    user.password_changed_at = utcnow()
    _cancel_pending(db, user.id)
    db.commit()
    # Same as a forgotten-password reset: whoever knew the old password is signed out everywhere.
    sessions.revoke_all_for_user(db, user.id)
    mail.send(password_changed_mail(user.email, user.language))


def get_preferences(db: DbSession, user: User, building_id: uuid.UUID) -> Preferences:
    _require_building(db, user, building_id)
    record = _find_preferences(db, user.id, building_id)
    # No row yet means the defaults: everything on.
    return Preferences.model_validate(record.settings if record else {})


def save_preferences(db: DbSession, user: User, building_id: uuid.UUID, data: Preferences) -> Preferences:
    _require_building(db, user, building_id)
    # The lock stops two parallel first saves from both inserting a row (user_id, building_id is unique).
    _lock_user(db, user)
    record = _find_preferences(db, user.id, building_id)
    if record is None:
        record = NotificationPreference(user_id=user.id, building_id=building_id, settings={})
        db.add(record)
    record.settings = data.model_dump(by_alias=True)
    db.commit()
    return data


def _lock_user(db: DbSession, user: User) -> User:
    """Reloads the user and locks the row until commit (SELECT ... FOR UPDATE).

    Two profile requests of the same person then run one after the other, never interleaved.
    """
    return db.scalars(
        select(User).where(User.id == user.id).with_for_update().execution_options(populate_existing=True)
    ).one()


def _require_password(user: User, password: str) -> None:
    if not verify_password(user.password_hash, password):
        raise ApiError.invalid_credentials()


def _new_value(db: DbSession, user: User, data: ChangeIn) -> tuple[str, str]:
    """Checks the new value. Returns it and the address the code goes to."""
    value = data.value.strip()
    if data.kind == "email":
        try:
            value = _email.validate_python(value)
        except ValidationError:
            raise _invalid("Невалиден имейл") from None
        if value == user.email or db.scalar(select(User.id).where(User.email == value)):
            raise ApiError(409, ErrorCode.EMAIL_TAKEN, "Email already used")
        return value, value  # the code goes to the new address: it proves the person owns it
    if not 2 <= len(value) <= 120:
        raise _invalid("Въведи име между 2 и 120 символа")
    return value, user.email


def _invalid(message: str) -> ApiError:
    return ApiError(400, ErrorCode.VALIDATION_FAILED, "Invalid value", {"value": message})


def _cancel_pending(db: DbSession, user_id: uuid.UUID) -> None:
    db.execute(
        update(ProfileChange)
        .where(ProfileChange.user_id == user_id, ProfileChange.used_at.is_(None))
        .values(used_at=utcnow())
    )


def _live_change(db: DbSession, user: User, change_id: uuid.UUID) -> ProfileChange:
    """The person's pending change, or TOKEN_INVALID if it is used, expired or blocked."""
    record = db.scalar(
        select(ProfileChange)
        .where(ProfileChange.id == change_id, ProfileChange.user_id == user.id)
        .with_for_update()
    )
    if (
        record is None
        or record.used_at is not None
        or record.expires_at < utcnow()
        or record.attempts >= MAX_ATTEMPTS
        or record.credential_hash != sha256(user.password_hash)
    ):
        raise ApiError.token_invalid()
    return record


def _send_new_code(db: DbSession, mail: MailService, record: ProfileChange, lang: str) -> None:
    """Gives the change a new code, e-mails it and commits. If the mail fails, nothing is saved."""
    code = random_digits(CODE_LENGTH)
    record.code_hash = _code_hash(record, code)
    try:
        mail.send(profile_code_mail(record.target, code, lang), strict=True)
    except (OSError, smtplib.SMTPException):
        db.rollback()
        raise ApiError(503, ErrorCode.INTERNAL, "Could not deliver verification code") from None
    db.commit()


def _code_hash(record: ProfileChange, code: str) -> str:
    """Keyed hash bound to the change: the same digits are useless for another change or value."""
    message = f"profile:{record.id}:{record.user_id}:{record.kind}:{record.value}:{code}"
    return hmac_sha256(message, get_settings().jwt_secret)


def _challenge_out(record: ProfileChange) -> ChallengeOut:
    return ChallengeOut(
        id=record.id,
        kind=record.kind,
        target=_masked(record.target),
        expires_at=_as_utc(record.expires_at),
        resend_at=_as_utc(record.created_at + RESEND_AFTER),
        test_delivery=get_settings().app_env != "production",
    )


def _masked(email: str) -> str:
    name, _, domain = email.partition("@")
    return name[:2] + "***@" + domain


def _as_utc(value: datetime | None) -> datetime | None:
    """Columns store UTC without a zone; marking it makes JSON end in "Z", so phones read it right."""
    return value.replace(tzinfo=UTC) if value else None


def _require_building(db: DbSession, user: User, building_id: uuid.UUID) -> None:
    """Only approved members of the building may read or change its settings."""
    if not any(b.id == building_id for b in overview(db, user).buildings):
        raise ApiError(404, ErrorCode.NOT_FOUND, "Building not found")


def _find_preferences(
    db: DbSession, user_id: uuid.UUID, building_id: uuid.UUID
) -> NotificationPreference | None:
    return db.scalar(
        select(NotificationPreference).where(
            NotificationPreference.user_id == user_id, NotificationPreference.building_id == building_id
        )
    )
