"""Request and response shapes of /api/profile. JSON uses camelCase, Python snake_case."""

import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field, field_validator
from pydantic_core import PydanticCustomError

from app.auth.schemas import CamelModel, FilledPassword, NewPassword
from app.buildings.schemas import MyBuildingOut

CODE_LENGTH = 6


class ChangeIn(CamelModel):
    """Start a change of name or e-mail. The new value is checked in the service, by kind."""

    kind: Literal["name", "email"]
    value: str = Field(min_length=1, max_length=254)
    password: FilledPassword


class ConfirmIn(CamelModel):
    code: str = Field(pattern=rf"^[0-9]{{{CODE_LENGTH}}}$")


class PhoneIn(CamelModel):
    """The phone is only a contact for neighbours, so the password is enough: no SMS code.

    An empty value removes the number.
    """

    phone: str = Field(max_length=32)
    password: FilledPassword

    @field_validator("phone")
    @classmethod
    def normalize(cls, value: str) -> str | None:
        value = re.sub(r"[\s()\-]", "", value)
        if not value:
            return None
        if value.startswith("00"):
            value = "+" + value[2:]
        if not re.fullmatch(r"\+[1-9][0-9]{7,14}", value):
            raise PydanticCustomError("invalid", "Въведи номер с международен код, напр. +359888123456")
        return value


class PasswordIn(CamelModel):
    current_password: FilledPassword
    new_password: NewPassword
    repeat_password: str


class Preferences(CamelModel):
    """Which notifications a person wants from one building. Important ones cannot be turned off."""

    chat: bool = True
    polls: bool = True
    meetings: bool = True
    issues: bool = True
    finance: bool = True
    important: Literal[True] = True
    mute_chat: bool = False

    @field_validator("chat", "polls", "meetings", "issues", "finance", "mute_chat", mode="before")
    @classmethod
    def boolean_only(cls, value: object) -> object:
        # Without this, Pydantic would also accept "yes", 1 and similar.
        if not isinstance(value, bool):
            raise PydanticCustomError("invalid", "Избери включено или изключено")
        return value


class ProfileOut(CamelModel):
    full_name: str
    email: str
    phone: str | None
    photo_url: str | None = None
    language: str = "bg"
    password_changed_at: datetime | None
    buildings: list[MyBuildingOut]


class LanguageIn(CamelModel):
    language: Literal["bg", "en"]


class ChallengeOut(CamelModel):
    """A change waiting for its code. The code itself is never in a response."""

    id: uuid.UUID
    kind: str
    target: str  # where the code went, partly hidden: "ma***@example.com"
    expires_at: datetime
    resend_at: datetime
    # True outside production: the app shows that a missing mail server puts the code in the log.
    test_delivery: bool


class ConfirmOut(CamelModel):
    # After an e-mail change every session ends, so the app must send the person to sign in.
    sign_in_required: bool
