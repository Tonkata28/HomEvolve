"""Sessions: a short-lived access token (JWT) plus a rotating refresh token.

The refresh token is "<session id>.<secret>"; only the SHA-256 of the secret is stored.
"""

import uuid
from datetime import timedelta

import jwt
from sqlalchemy import select, update
from sqlalchemy.orm import Session as DbSession

from app.auth.models import Session, User
from app.auth.schemas import SessionOut, UserOut
from app.auth.tokens import random_token, safe_equal, sha256
from app.config import get_settings
from app.db import utcnow
from app.errors import ApiError

ACCESS_TOKEN_TTL = timedelta(minutes=15)
SESSION_TTL = timedelta(days=30)


def to_user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        email_verified=user.email_verified_at is not None,
    )


def create_session(db: DbSession, user: User, user_agent: str | None) -> SessionOut:
    secret = random_token()
    session = Session(
        user_id=user.id,
        refresh_token_hash=sha256(secret),
        user_agent=user_agent[:255] if user_agent else None,
        expires_at=utcnow() + SESSION_TTL,
    )
    db.add(session)
    db.commit()
    return _session_out(user, session.id, secret)


def rotate(db: DbSession, refresh_token: str) -> SessionOut:
    """Exchanges a refresh token for a new pair and invalidates the old one.

    Presenting an already-used token means it was copied, so the whole session is revoked.
    """
    session_id, _, secret = refresh_token.partition(".")
    parsed_id = _parse_uuid(session_id)
    if parsed_id is None or not secret:
        raise ApiError.unauthenticated()

    session = db.get(Session, parsed_id)
    if session is None or session.revoked_at is not None or session.expires_at < utcnow():
        raise ApiError.unauthenticated()
    if not safe_equal(session.refresh_token_hash, sha256(secret)):
        revoke(db, session.id)
        raise ApiError.unauthenticated()

    next_secret = random_token()
    session.refresh_token_hash = sha256(next_secret)
    session.last_used_at = utcnow()
    session.expires_at = utcnow() + SESSION_TTL
    db.commit()
    return _session_out(session.user, session.id, next_secret)


def revoke(db: DbSession, session_id: uuid.UUID) -> None:
    db.execute(
        update(Session)
        .where(Session.id == session_id, Session.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    db.commit()


def revoke_all_for_user(db: DbSession, user_id: uuid.UUID) -> None:
    db.execute(
        update(Session)
        .where(Session.user_id == user_id, Session.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    db.commit()


def revoke_by_refresh_token(db: DbSession, refresh_token: str) -> None:
    """Signs the session out given only its refresh token; quietly ignores unknown tokens."""
    session_id = _parse_uuid(refresh_token.partition(".")[0])
    if session_id is not None:
        revoke(db, session_id)


def authenticate(db: DbSession, access_token: str) -> User:
    """Checks an access token and that its session is still alive. Returns the user."""
    try:
        payload = jwt.decode(access_token, get_settings().jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise ApiError.unauthenticated() from None

    session_id = _parse_uuid(str(payload.get("sid", "")))
    session = db.scalar(select(Session).where(Session.id == session_id)) if session_id else None
    if (
        session is None
        or session.revoked_at is not None
        or session.expires_at < utcnow()
        or str(session.user_id) != payload.get("sub")
    ):
        raise ApiError.unauthenticated()
    return session.user


def _session_out(user: User, session_id: uuid.UUID, secret: str) -> SessionOut:
    now = utcnow()
    payload = {
        "sub": str(user.id),  # who
        "sid": str(session_id),  # which session: lets the server reject tokens of a revoked one at once
        "iat": now,
        "exp": now + ACCESS_TOKEN_TTL,
    }
    access_token = jwt.encode(payload, get_settings().jwt_secret, algorithm="HS256")
    return SessionOut(
        access_token=access_token, refresh_token=f"{session_id}.{secret}", user=to_user_out(user)
    )


def _parse_uuid(value: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(value)
    except ValueError:
        return None
