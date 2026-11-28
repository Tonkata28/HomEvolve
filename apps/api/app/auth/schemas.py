"""Request and response shapes of /api/auth.

The checks and Bulgarian messages are the same as the forms in the app
(packages/shared/src/auth.schemas.ts): the app checks for instant feedback,
the server checks for real. JSON uses camelCase (fullName), Python uses snake_case.
"""

import re
import uuid
from typing import Annotated, Literal

from email_validator import EmailNotValidError, validate_email
from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, StringConstraints
from pydantic.alias_generators import to_camel
from pydantic_core import PydanticCustomError

PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 128
RESET_CODE_LENGTH = 6


def _fail(message: str) -> PydanticCustomError:
    # A custom error keeps the message exactly as written (no "Value error, ..." prefix).
    return PydanticCustomError("invalid", message)


def _require_text(message: str):
    """Before the real check: anything that is not text counts as 'not filled in'."""

    def check(value: object) -> object:
        if not isinstance(value, str):
            raise _fail(message)
        return value

    return BeforeValidator(check)


def _check_email(value: str) -> str:
    value = value.strip().lower()
    if not value:
        raise _fail("Въведи имейл")
    if len(value) > 254:
        raise _fail("Невалиден имейл")
    try:
        validate_email(value, check_deliverability=False)
    except EmailNotValidError:
        raise _fail("Невалиден имейл") from None
    return value


def _check_new_password(value: str) -> str:
    if len(value) < PASSWORD_MIN_LENGTH:
        raise _fail(f"Поне {PASSWORD_MIN_LENGTH} символа")
    if len(value) > PASSWORD_MAX_LENGTH:
        raise _fail(f"Най-много {PASSWORD_MAX_LENGTH} символа")
    return value


def _check_full_name(value: str) -> str:
    value = value.strip()
    if len(value) < 2:
        raise _fail("Въведи име и фамилия")
    if len(value) > 120:
        raise _fail("Името е твърде дълго")
    return value


def _check_filled_password(value: str) -> str:
    if not value:
        raise _fail("Въведи парола")
    return value


def _check_reset_code(value: str) -> str:
    value = value.strip()
    if not re.fullmatch(rf"\d{{{RESET_CODE_LENGTH}}}", value):
        raise _fail(f"Кодът е от {RESET_CODE_LENGTH} цифри")
    return value


def _check_accepted(value: object) -> bool:
    if value is not True:
        raise _fail("Нужно е съгласие с условията")
    return True


Email = Annotated[str, _require_text("Въведи имейл"), AfterValidator(_check_email)]
NewPassword = Annotated[str, _require_text("Въведи парола"), AfterValidator(_check_new_password)]
FilledPassword = Annotated[str, _require_text("Въведи парола"), AfterValidator(_check_filled_password)]
# Random secrets the server handed out earlier; length limits stop absurd input early.
Secret = Annotated[str, StringConstraints(min_length=20, max_length=200)]


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class RegisterIn(CamelModel):
    full_name: Annotated[str, _require_text("Въведи име и фамилия"), AfterValidator(_check_full_name)]
    email: Email
    password: NewPassword
    accepted_terms: Annotated[object, AfterValidator(_check_accepted)]
    # The app's language at sign-up, so the confirmation e-mail is already in it.
    language: Literal["bg", "en"] = "bg"


class LoginIn(CamelModel):
    email: Email
    password: FilledPassword


class EmailIn(CamelModel):
    email: Email


class VerifyEmailIn(CamelModel):
    token: Secret


class WaitTokenIn(CamelModel):
    wait_token: Secret


class ResetPasswordIn(CamelModel):
    email: Email
    code: Annotated[str, _require_text("Въведи кода"), AfterValidator(_check_reset_code)]
    new_password: NewPassword


class RefreshIn(CamelModel):
    refresh_token: Secret


class DeleteAccountIn(CamelModel):
    password: FilledPassword


class UserOut(CamelModel):
    id: uuid.UUID
    email: str
    full_name: str
    email_verified: bool


class SessionOut(CamelModel):
    access_token: str
    refresh_token: str
    user: UserOut


class RegistrationOut(CamelModel):
    email: str
    # Held by the device that registered. Once the e-mail is confirmed (maybe on another device),
    # it can be exchanged for a session, so the person does not have to sign in again.
    wait_token: str
