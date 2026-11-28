"""„Проверка на касата“: the controller counts the cash (ЗУЕС чл. 24, ал. 5).

At least once a year the controller compares the cash in the box with the cash book and reports to
the general meeting; when something is wrong, with a констативен протокол. Here the controller saves
the count; the app adds what the book says at that moment. Everyone in the condominium sees the
reports, as the general meeting would. Nothing can change or delete a check (a database trigger).
"""

import uuid
from datetime import UTC
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings import access
from app.cash.models import CashCheck
from app.cash.schemas import CashCheckIn, CashCheckOut, CashChecksOut
from app.cash.service import cash_balance
from app.db import utcnow
from app.errors import ApiError, ErrorCode


def checks(db: DbSession, user: User, condominium_id: uuid.UUID) -> CashChecksOut:
    if not access.is_member(db, user, condominium_id):
        raise ApiError(404, ErrorCode.NOT_FOUND, "Not found")
    rows = db.scalars(
        select(CashCheck)
        .where(CashCheck.condominium_id == condominium_id)
        .order_by(CashCheck.checked_on.desc(), CashCheck.created_at.desc())
    ).all()
    return CashChecksOut(
        checks=[_out(c) for c in rows],
        can_check=access.is_controller(db, user, condominium_id),
        book_cents=cash_balance(db, condominium_id),
    )


def add_check(db: DbSession, user: User, condominium_id: uuid.UUID, data: CashCheckIn) -> CashCheckOut:
    if not access.is_controller(db, user, condominium_id):
        raise ApiError(403, ErrorCode.FORBIDDEN, "Only the controller checks the cash")
    if data.checked_on > utcnow().replace(tzinfo=UTC).astimezone(ZoneInfo("Europe/Sofia")).date():
        raise _invalid("checkedOn", "Датата е в бъдещето")
    findings = (data.findings or "").strip() or None
    if data.result == "VIOLATION" and not findings:
        raise _invalid("findings", "При нарушение опиши какво е установено (констативен протокол)")
    check = CashCheck(
        condominium_id=condominium_id,
        checked_on=data.checked_on,
        counted_cents=data.counted_cents,
        book_cents=cash_balance(db, condominium_id),
        result=data.result,
        findings=findings,
        author_id=user.id,
        author_name=user.full_name,
    )
    db.add(check)
    db.commit()
    return _out(check)


def _out(check: CashCheck) -> CashCheckOut:
    return CashCheckOut(
        id=check.id,
        checked_on=check.checked_on,
        counted_cents=check.counted_cents,
        book_cents=check.book_cents,
        difference_cents=check.counted_cents - check.book_cents,
        result=check.result,  # type: ignore[arg-type]
        findings=check.findings,
        author_name=check.author_name,
        created_at=check.created_at,
    )


def _invalid(field: str, message: str) -> ApiError:
    return ApiError(400, ErrorCode.VALIDATION_FAILED, "Invalid", {field: message})
