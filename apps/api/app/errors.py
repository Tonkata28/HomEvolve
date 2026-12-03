"""One error format for every endpoint: {"code", "message", "fields"?}.

The app maps each code to a Bulgarian message; the API never sends UI text,
except validation messages, which match the forms in the app word for word.
Codes must stay in sync with packages/shared/src/errors.ts.
"""

import logging
import re
from enum import StrEnum

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("homevolve")


class ErrorCode(StrEnum):
    VALIDATION_FAILED = "VALIDATION_FAILED"
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
    EMAIL_NOT_VERIFIED = "EMAIL_NOT_VERIFIED"
    EMAIL_TAKEN = "EMAIL_TAKEN"
    TOKEN_INVALID = "TOKEN_INVALID"
    UNAUTHENTICATED = "UNAUTHENTICATED"
    FORBIDDEN = "FORBIDDEN"
    NOT_FOUND = "NOT_FOUND"
    RATE_LIMITED = "RATE_LIMITED"
    JOIN_CODE_NOT_FOUND = "JOIN_CODE_NOT_FOUND"
    ALREADY_JOINED = "ALREADY_JOINED"
    REQUEST_EXISTS = "REQUEST_EXISTS"
    REQUEST_NOT_PENDING = "REQUEST_NOT_PENDING"
    ALREADY_MANAGED = "ALREADY_MANAGED"
    DUPLICATE_DOCUMENT = "DUPLICATE_DOCUMENT"
    INTERNAL = "INTERNAL"


class ApiError(Exception):
    """The only exception business code raises."""

    def __init__(self, status: int, code: ErrorCode, message: str, fields: dict[str, str] | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.fields = fields

    @classmethod
    def invalid_credentials(cls) -> "ApiError":
        return cls(401, ErrorCode.INVALID_CREDENTIALS, "Wrong e-mail or password")

    @classmethod
    def unauthenticated(cls) -> "ApiError":
        return cls(401, ErrorCode.UNAUTHENTICATED, "Sign in required")

    @classmethod
    def token_invalid(cls) -> "ApiError":
        return cls(400, ErrorCode.TOKEN_INVALID, "Token is invalid or expired")


def error_response(status: int, code: ErrorCode, message: str, fields: dict[str, str] | None = None):
    body: dict[str, object] = {"code": code, "message": message}
    if fields:
        body["fields"] = fields
    return JSONResponse(status_code=status, content=body)


# Message shown when a field is missing or not a string at all. Same texts as the app's forms.
REQUIRED_MESSAGES = {
    "email": "Въведи имейл",
    "password": "Въведи парола",
    "newPassword": "Въведи парола",
    "fullName": "Въведи име и фамилия",
    "code": "Въведи кода",
    "acceptedTerms": "Нужно е съгласие с условията",
    "unitIds": "Избери обект",
    "name": "Въведи име на сградата",
    "city": "Въведи град или село",
    "address": "Въведи улица и номер",
    "bankAccount.holder": "Въведи титуляря",
    "bankAccount.iban": "Въведи IBAN",
    "bankAccount.bankName": "Въведи банката",
}

STATUS_CODES = {
    400: ErrorCode.VALIDATION_FAILED,
    401: ErrorCode.UNAUTHENTICATED,
    403: ErrorCode.FORBIDDEN,
    404: ErrorCode.NOT_FOUND,
    429: ErrorCode.RATE_LIMITED,
}


# The protocol form sends many fields at once and shows one message: it has to say which field.
PROTOCOL_LABELS = {
    "chair": "Кой председателства",
    "secretary": "Кой води протокола",
    "present": "Колко души присъстват",
    "representedUnits": "Колко обекта са представени",
    "summary": "Какво беше обсъдено",
    "proposal": "Предложението",
    "followUp": "Последващи действия",
    "notes": "Други бележки",
    "votesFor": "Гласове „за“",
    "votesAgainst": "Гласове „против“",
    "votesAbstain": "Въздържали се",
}


def _plain_message(issue: dict, name: str) -> str:
    """Pydantic's English text says nothing to a user; this says what to change, in Bulgarian."""
    kind, ctx = issue["type"], issue.get("ctx") or {}
    if kind == "invalid":  # our own checks (PydanticCustomError), already written for people
        return issue["msg"]
    if kind == "string_too_short":
        n = ctx.get("min_length", 1)
        return (
            "Попълни полето"
            if n <= 1 or not str(issue.get("input") or "").strip()
            else f"Трябват поне {n} знака"
        )
    if kind == "string_too_long":
        return f"Най-много {ctx.get('max_length')} знака"
    if kind == "too_short":
        return f"Нужни са поне {ctx.get('min_length')}"
    if kind == "too_long":
        return f"Най-много {ctx.get('max_length')} на брой"
    if kind == "greater_than_equal":
        return f"Числото трябва да е поне {ctx.get('ge')}"
    if kind == "greater_than":
        return f"Числото трябва да е над {ctx.get('gt')}"
    if kind == "less_than_equal":
        return f"Числото трябва да е най-много {ctx.get('le')}"
    if kind == "less_than":
        return f"Числото трябва да е под {ctx.get('lt')}"
    if kind in (
        "int_parsing",
        "int_type",
        "int_from_float",
        "float_parsing",
        "float_type",
        "decimal_parsing",
    ):
        return "Въведи число"
    if kind == "missing":
        return "Попълни полето"
    if kind == "string_type":
        return "Въведи текст"
    if kind in ("bool_type", "bool_parsing"):
        return "Избери „да“ или „не“"
    if kind in ("literal_error", "enum"):
        return "Избери една от възможностите"
    if kind in ("uuid_parsing", "uuid_type"):
        return "Избери от списъка"
    if kind.startswith(("date", "datetime", "time")):
        return "Въведи валидна дата"
    if kind == "value_error" and "email" in name.lower():
        return "Въведи валиден имейл"
    return "Провери стойността на полето"


def validation_fields(error: RequestValidationError, path: str = "") -> dict[str, str]:
    """Turns Pydantic's error list into {field: first message}, the shape the forms read."""
    fields: dict[str, str] = {}
    for issue in error.errors():
        # loc looks like ("body", "email"); a broken body as a whole is reported under "_".
        name = ".".join(str(part) for part in issue["loc"][1:]) or "_"
        if issue["type"] in ("missing", "string_type", "bool_type") and name in REQUIRED_MESSAGES:
            message = REQUIRED_MESSAGES[name]
        else:
            message = _plain_message(issue, name)
            label = PROTOCOL_LABELS.get(name.rsplit(".", 1)[-1]) if "/protocol" in path else None
            if label and issue["type"] != "invalid":
                # "items.1.summary": the agenda items are numbered from 1 on the screen.
                item = re.match(r"items\.(\d+)\.", name)
                where = f"Точка {int(item.group(1)) + 1}, {label[0].lower()}{label[1:]}" if item else label
                message = f"{where}: {message[0].lower()}{message[1:]}"
        fields.setdefault(name, message)
    return fields


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def handle_api_error(_: Request, exc: ApiError):
        return error_response(exc.status, exc.code, exc.message, exc.fields)

    @app.exception_handler(RequestValidationError)
    async def handle_validation(request: Request, exc: RequestValidationError):
        fields = validation_fields(exc, request.url.path)
        return error_response(400, ErrorCode.VALIDATION_FAILED, "Validation failed", fields)

    @app.exception_handler(StarletteHTTPException)
    async def handle_http(_: Request, exc: StarletteHTTPException):
        # Raised by the framework itself: unknown route, wrong method.
        code = STATUS_CODES.get(exc.status_code, ErrorCode.INTERNAL)
        return error_response(exc.status_code, code, str(exc.detail))

    @app.exception_handler(Exception)
    async def handle_unexpected(_: Request, exc: Exception):
        # Logged in full, but the client never sees stack traces or database details.
        logger.exception("Unhandled error", exc_info=exc)
        return error_response(500, ErrorCode.INTERNAL, "Internal server error")
