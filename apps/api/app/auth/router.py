"""HTTP endpoints of /api/auth. Each one only reads the request and calls the service."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request, Response
from sqlalchemy.orm import Session as DbSession

from app.auth import service, sessions
from app.auth.models import User
from app.auth.schemas import (
    DeleteAccountIn,
    EmailIn,
    LoginIn,
    RefreshIn,
    RegisterIn,
    RegistrationOut,
    ResetPasswordIn,
    SessionOut,
    UserOut,
    VerifyEmailIn,
    WaitTokenIn,
)
from app.db import get_db
from app.errors import ApiError
from app.mail.service import MailService, get_mail
from app.rate_limit import sensitive_limit

router = APIRouter(prefix="/auth", tags=["auth"])

Db = Annotated[DbSession, Depends(get_db)]
Mail = Annotated[MailService, Depends(get_mail)]
UserAgent = Annotated[str | None, Header()]
# Stricter limit for endpoints that accept passwords or codes, or send e-mail.
SENSITIVE = [Depends(sensitive_limit)]


def current_user(request: Request, db: Db) -> User:
    """Requires a valid "Authorization: Bearer <access token>" header."""
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme != "Bearer" or not token:
        raise ApiError.unauthenticated()
    return sessions.authenticate(db, token)


CurrentUser = Annotated[User, Depends(current_user)]


@router.post("/register", status_code=201, dependencies=SENSITIVE)
def register(body: RegisterIn, db: Db, mail: Mail) -> RegistrationOut:
    return service.register(db, mail, body)


@router.post("/resend-verification", status_code=204, dependencies=SENSITIVE)
def resend_verification(body: EmailIn, db: Db, mail: Mail) -> None:
    service.resend_verification(db, mail, body.email)


@router.post("/verify-email", dependencies=SENSITIVE)
def verify_email(body: VerifyEmailIn, db: Db, user_agent: UserAgent = None) -> SessionOut:
    return service.verify_email(db, body.token, user_agent)


@router.post(
    "/complete-registration", response_model=SessionOut, responses={202: {"description": "Still waiting"}}
)
def complete_registration(body: WaitTokenIn, db: Db, user_agent: UserAgent = None):
    """200 with a session once the e-mail is confirmed; 202 with no body while still waiting."""
    session = service.complete_registration(db, body.wait_token, user_agent)
    if session is None:
        return Response(status_code=202)
    return session


@router.post("/login", dependencies=SENSITIVE)
def login(body: LoginIn, db: Db, user_agent: UserAgent = None) -> SessionOut:
    return service.login(db, body, user_agent)


@router.post("/refresh")
def refresh(body: RefreshIn, db: Db) -> SessionOut:
    return sessions.rotate(db, body.refresh_token)


@router.post("/logout", status_code=204)
def logout(body: RefreshIn, db: Db) -> None:
    sessions.revoke_by_refresh_token(db, body.refresh_token)


@router.post("/forgot-password", status_code=204, dependencies=SENSITIVE)
def forgot_password(body: EmailIn, db: Db, mail: Mail) -> None:
    service.request_password_reset(db, mail, body.email)


@router.post("/reset-password", status_code=204, dependencies=SENSITIVE)
def reset_password(body: ResetPasswordIn, db: Db) -> None:
    service.reset_password(db, body)


@router.get("/me")
def me(user: CurrentUser) -> UserOut:
    return sessions.to_user_out(user)


@router.delete("/me", status_code=204, dependencies=SENSITIVE)
def delete_account(body: DeleteAccountIn, user: CurrentUser, db: Db) -> None:
    """Account deletion from inside the app (required by Google Play)."""
    service.delete_account(db, user, body.password)
