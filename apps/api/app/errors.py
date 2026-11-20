"""One error format for every endpoint: {"code", "message", "fields"?}.

The app maps each code to a Bulgarian message; the API never sends UI text,
except validation messages, which match the forms in the app word for word.
Codes must stay in sync with packages/shared/src/errors.ts.
"""

import logging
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
    LOW_CASH = "LOW_CASH"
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


def validation_fields(error: RequestValidationError) -> dict[str, str]:
    """Turns Pydantic's error list into {field: first message}, the shape the forms read."""
    fields: dict[str, str] = {}
    for issue in error.errors():
        # loc looks like ("body", "email"); a broken body as a whole is reported under "_".
        name = ".".join(str(part) for part in issue["loc"][1:]) or "_"
        if issue["type"] in ("missing", "string_type", "bool_type") and name in REQUIRED_MESSAGES:
            message = REQUIRED_MESSAGES[name]
        else:
            message = issue["msg"]
        fields.setdefault(name, message)
    return fields


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def handle_api_error(_: Request, exc: ApiError):
        return error_response(exc.status, exc.code, exc.message, exc.fields)

    @app.exception_handler(RequestValidationError)
    async def handle_validation(_: Request, exc: RequestValidationError):
        return error_response(400, ErrorCode.VALIDATION_FAILED, "Validation failed", validation_fields(exc))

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
