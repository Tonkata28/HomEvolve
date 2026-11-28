"""Account flows: registration, e-mail confirmation, login, forgotten password, deletion."""

import uuid
from datetime import timedelta
from urllib.parse import quote

from sqlalchemy import delete, select
from sqlalchemy.orm import Session as DbSession

from app.auth import erasure, sessions
from app.auth.models import EmailToken, EmailTokenType, User
from app.auth.passwords import hash_password, verify_against_dummy, verify_password
from app.auth.schemas import (
    RESET_CODE_LENGTH,
    LoginIn,
    RegisterIn,
    RegistrationOut,
    ResetPasswordIn,
    SessionOut,
)
from app.auth.tokens import hmac_sha256, random_digits, random_token, safe_equal, sha256
from app.config import get_settings
from app.db import utcnow
from app.errors import ApiError, ErrorCode
from app.mail.service import MailService, OutgoingMail
from app.mail.templates import reset_password_mail, verify_email_mail

VERIFY_LINK_TTL = timedelta(hours=24)
RESET_CODE_TTL = timedelta(minutes=15)
RESET_CODE_MAX_ATTEMPTS = 5


def register(db: DbSession, mail: MailService, data: RegisterIn) -> RegistrationOut:
    user = _find_by_email(db, data.email)
    if user is not None and user.email_verified_at is not None:
        raise ApiError(409, ErrorCode.EMAIL_TAKEN, "E-mail is already registered")

    password_hash = hash_password(data.password)
    if user is None:
        user = User(
            email=data.email, full_name=data.full_name, password_hash=password_hash, language=data.language
        )
        db.add(user)
    else:
        # An unconfirmed earlier attempt proves nothing about who owns the address,
        # so a new registration simply replaces it.
        user.full_name = data.full_name
        user.password_hash = password_hash
        user.language = data.language
    user.terms_accepted_at = utcnow()
    db.flush()  # gives the new user an id before tokens point to it

    message = _new_verification_mail(db, user)
    wait_token = random_token()
    _replace_token(db, user.id, EmailTokenType.REGISTRATION_WAIT, sha256(wait_token), VERIFY_LINK_TTL)
    db.commit()
    mail.send(message)  # only after the token is saved, so the link always works
    return RegistrationOut(email=user.email, wait_token=wait_token)


def resend_verification(db: DbSession, mail: MailService, email: str) -> None:
    """Always succeeds from the caller's point of view, so it cannot be used to probe e-mails."""
    user = _find_by_email(db, email)
    if user is not None and user.email_verified_at is None:
        message = _new_verification_mail(db, user)
        db.commit()
        mail.send(message)


def verify_email(db: DbSession, token: str, user_agent: str | None) -> SessionOut:
    record = _find_live_token(db, EmailTokenType.VERIFY_EMAIL, sha256(token))
    if record is None:
        raise ApiError.token_invalid()

    record.used_at = utcnow()
    if record.user.email_verified_at is None:
        record.user.email_verified_at = utcnow()
    db.commit()
    return sessions.create_session(db, record.user, user_agent)


def complete_registration(db: DbSession, wait_token: str, user_agent: str | None) -> SessionOut | None:
    """Asked again and again by the device that registered while it shows "confirm your e-mail".

    Returns None while the e-mail is still unconfirmed.
    """
    record = _find_live_token(db, EmailTokenType.REGISTRATION_WAIT, sha256(wait_token))
    if record is None:
        raise ApiError.token_invalid()
    if record.user.email_verified_at is None:
        return None
    record.used_at = utcnow()
    db.commit()
    return sessions.create_session(db, record.user, user_agent)


def login(db: DbSession, data: LoginIn, user_agent: str | None) -> SessionOut:
    user = _find_by_email(db, data.email)
    if user is None:
        verify_against_dummy(data.password)
        raise ApiError.invalid_credentials()
    if not verify_password(user.password_hash, data.password):
        raise ApiError.invalid_credentials()
    # Checked only after the password, so this state is revealed to the owner alone.
    if user.email_verified_at is None:
        raise ApiError(403, ErrorCode.EMAIL_NOT_VERIFIED, "E-mail is not verified")
    return sessions.create_session(db, user, user_agent)


def request_password_reset(db: DbSession, mail: MailService, email: str) -> None:
    """Always succeeds from the caller's point of view."""
    user = _find_by_email(db, email)
    if user is None:
        return
    code = random_digits(RESET_CODE_LENGTH)
    _replace_token(
        db, user.id, EmailTokenType.RESET_PASSWORD, _hash_reset_code(user.id, code), RESET_CODE_TTL
    )
    db.commit()
    mail.send(reset_password_mail(user.email, code, user.language))


def reset_password(db: DbSession, data: ResetPasswordIn) -> None:
    user = _find_by_email(db, data.email)
    record = None
    if user is not None:
        record = db.scalar(
            select(EmailToken).where(
                EmailToken.user_id == user.id,
                EmailToken.type == EmailTokenType.RESET_PASSWORD,
                EmailToken.used_at.is_(None),
                EmailToken.expires_at > utcnow(),
            )
        )
    if user is None or record is None or record.attempts >= RESET_CODE_MAX_ATTEMPTS:
        raise ApiError.token_invalid()

    if not safe_equal(record.token_hash, _hash_reset_code(user.id, data.code)):
        # Count the wrong guess; after a few the code stops working altogether.
        record.attempts += 1
        db.commit()
        raise ApiError.token_invalid()

    user.password_hash = hash_password(data.new_password)
    user.password_changed_at = utcnow()
    # Receiving the code proves control of the mailbox, which is what verification means.
    if user.email_verified_at is None:
        user.email_verified_at = utcnow()
    record.used_at = utcnow()
    db.commit()
    # Whoever knew the old password is signed out everywhere.
    sessions.revoke_all_for_user(db, user.id)


def delete_account(db: DbSession, user: User, password: str) -> None:
    """Permanently removes the account; what stays and why is described in erasure.py."""
    if not verify_password(user.password_hash, password):
        raise ApiError.invalid_credentials()
    erasure.erase(db, user)
    db.commit()


def _find_by_email(db: DbSession, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email))


def _find_live_token(db: DbSession, token_type: EmailTokenType, token_hash: str) -> EmailToken | None:
    return db.scalar(
        select(EmailToken).where(
            EmailToken.type == token_type,
            EmailToken.token_hash == token_hash,
            EmailToken.used_at.is_(None),
            EmailToken.expires_at > utcnow(),
        )
    )


def _new_verification_mail(db: DbSession, user: User) -> OutgoingMail:
    """Stores a fresh link token (the caller commits) and returns the e-mail to send."""
    token = random_token()
    _replace_token(db, user.id, EmailTokenType.VERIFY_EMAIL, sha256(token), VERIFY_LINK_TTL)
    link = f"{get_settings().app_web_url}/verify-email?token={quote(token)}"
    return verify_email_mail(user.email, user.full_name, link, user.language)


def _replace_token(
    db: DbSession, user_id: uuid.UUID, token_type: EmailTokenType, token_hash: str, ttl: timedelta
) -> None:
    """Keeps at most one live token of each type per user: issuing a new one cancels the old."""
    db.execute(delete(EmailToken).where(EmailToken.user_id == user_id, EmailToken.type == token_type))
    db.add(EmailToken(user_id=user_id, type=token_type, token_hash=token_hash, expires_at=utcnow() + ttl))


def _hash_reset_code(user_id: uuid.UUID, code: str) -> str:
    return hmac_sha256(f"{user_id}:{code}", get_settings().jwt_secret)
