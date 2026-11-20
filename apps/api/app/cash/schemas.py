"""Request and response shapes of the cash book. Money is always whole cents."""

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import Field

from app.auth.schemas import CamelModel
from app.finance.models import FeeCategory
from app.finance.schemas import MAX_AMOUNT_CENTS, UnitFinanceOut

MAX_FILE_BYTES = 5 * 1024 * 1024


class DocumentIn(CamelModel):
    filename: str = Field(min_length=1, max_length=200)
    content_type: Literal["image/jpeg", "image/png", "application/pdf"]
    # The file as base64 text, so the app sends it in the same JSON as everything else.
    data: str = Field(min_length=4, max_length=MAX_FILE_BYTES * 4 // 3 + 8)


class DocumentOut(CamelModel):
    id: uuid.UUID
    filename: str
    content_type: str
    size: int
    created_at: datetime


class CashUnitOut(CamelModel):
    unit_id: uuid.UUID
    unit_label: str
    payer_name: str  # owners from the house book, comma-separated; "" if none is known
    registered: bool  # does any owner have an account?


class IncomeIn(CamelModel):
    unit_id: uuid.UUID
    charge_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)


class CashUnitFinanceOut(CamelModel):
    unit: CashUnitOut
    finance: UnitFinanceOut


class ReceiptOut(CamelModel):
    id: uuid.UUID
    number: int
    unit_label: str
    payer_name: str
    registered: bool
    covers: str  # "Ноември 2026 (5 пера), октомври 2026"
    amount_cents: int
    received_by: str
    created_at: datetime
    reversed: bool
    building_id: uuid.UUID
    condominium_id: uuid.UUID


class ExpenseIn(CamelModel):
    amount_cents: int = Field(gt=0, le=MAX_AMOUNT_CENTS)
    spent_on: date
    category: FeeCategory
    # Required with an invoice (the company on it); optional without one (a craftsman's name).
    supplier: str | None = Field(default=None, max_length=160)
    eik: str | None = Field(default=None, max_length=13)
    document_no: str | None = Field(default=None, max_length=40)
    document_id: uuid.UUID | None = None
    description: str = Field(min_length=2, max_length=300)
    no_document: bool = False
    no_document_reason: str | None = Field(default=None, max_length=300)
    craftsman_phone: str | None = Field(default=None, max_length=32)
    assembly_decision: str | None = Field(default=None, max_length=200)
    # Set after the person saw the duplicate warning and still wants to save (AT15).
    confirm_duplicate: bool = False
    # Set after the warning that the cash box holds less than this expense.
    confirm_low_cash: bool = False


class DisputeIn(CamelModel):
    text: str = Field(min_length=3, max_length=500)


class DecisionIn(CamelModel):
    approve: bool


class ReversalIn(CamelModel):
    receipt_id: uuid.UUID | None = None
    expense_id: uuid.UUID | None = None
    opening_balance_id: uuid.UUID | None = None
    reason: str = Field(min_length=3, max_length=300)


class DisputeOut(CamelModel):
    author: str
    text: str
    created_at: datetime


class ExpenseOut(CamelModel):
    id: uuid.UUID
    condominium_id: uuid.UUID
    building_id: uuid.UUID
    amount_cents: int
    spent_on: date
    category: FeeCategory
    supplier: str | None
    eik: str | None
    document_no: str | None
    document: DocumentOut | None
    description: str
    no_document: bool
    no_document_reason: str | None
    craftsman_phone: str | None
    assembly_decision: str | None
    created_by: str
    created_at: datetime
    # RECORDED, or for an expense without a document above the limit: AWAITING / APPROVED / REJECTED.
    status: Literal["RECORDED", "AWAITING_CONTROLLER", "APPROVED", "REJECTED"]
    decided_by: str | None
    disputes: list[DisputeOut]
    reversed_reason: str | None
    can_dispute: bool
    can_decide: bool
    can_reverse: bool


class BookEntryOut(CamelModel):
    """One row of the cash book (Figma 740:1511)."""

    kind: Literal["OPENING", "INCOME", "EXPENSE", "REVERSAL"]
    id: uuid.UUID  # opening balance id, receipt id, expense id or reversal id
    target_id: uuid.UUID | None  # for a reversal: the record it cancels
    title: str  # "Ап. 12 · Вход Б", supplier, "Сторно на № 000045"
    detail: str  # "Разписка № 000047 · Мария И.", "Фактура 0000004182 · Мария И.", reason
    amount_cents: int  # + money in, − money out
    created_at: datetime
    no_document: bool
    status: str | None
    reversed: bool


class OpeningBalanceIn(CamelModel):
    amount_cents: int = Field(gt=0, le=MAX_AMOUNT_CENTS)
    as_of: date
    fund: Literal["MAINTENANCE", "REPAIR"]
    note: str | None = Field(default=None, max_length=300)


class OpeningBalanceOut(CamelModel):
    id: uuid.UUID
    condominium_id: uuid.UUID
    amount_cents: int
    as_of: date
    fund: Literal["MAINTENANCE", "REPAIR"]
    note: str | None
    created_by: str
    created_at: datetime
    reversed_reason: str | None
    can_reverse: bool


class CashBookOut(CamelModel):
    condominium_id: uuid.UUID
    balance_cents: int
    # The opening balance that counts (not reversed), or None: the manager may enter one.
    opening_balance: OpeningBalanceOut | None
    undocumented_this_month_cents: int
    entries: list[BookEntryOut]
    next_receipt_number: int
    can_record: bool  # the manager records; the controller only looks


class ExpenseRowOut(CamelModel):
    id: uuid.UUID
    supplier: str | None
    description: str  # shown instead of a missing craftsman's name
    category: FeeCategory
    amount_cents: int
    spent_on: date
    no_document: bool
    status: str
    disputed: bool
    reversed: bool


class ControllerCandidateOut(CamelModel):
    person_id: uuid.UUID
    name: str
    units: str  # "Ап. 3 · Вход А"


class ControllerOut(CamelModel):
    current: ControllerCandidateOut | None
    candidates: list[ControllerCandidateOut]


class ControllerIn(CamelModel):
    person_id: uuid.UUID | None  # None removes the controller
