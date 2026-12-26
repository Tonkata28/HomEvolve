"""Tables of the cash book (FIN09–FIN10): cash received, cash spent, documents and corrections.

Nothing here is ever changed or deleted (a database trigger refuses it). A mistake is corrected
with a reversal: a new row that points to the old one and says why. A controller's decision
and an owner's dispute are new rows too, so the full story stays visible.
"""

import enum
import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, Enum, ForeignKey, Index, Integer, LargeBinary, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.buildings.models import Unit, _created_at, _uuid_pk
from app.db import Base
from app.finance.models import FeeCategory, Payment


def _fk(table: str, nullable: bool = False) -> Mapped:
    return mapped_column(
        UUID(as_uuid=True), ForeignKey(f"{table}.id", ondelete="RESTRICT"), nullable=nullable
    )


class CashReceipt(Base):
    """Cash handed to the manager for some charges. The numbers run 1, 2, 3… per condominium, no gaps."""

    __tablename__ = "cash_receipts"
    __table_args__ = (UniqueConstraint("condominium_id", "number"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    condominium_id: Mapped[uuid.UUID] = _fk("condominiums")
    number: Mapped[int] = mapped_column(Integer)
    # The payment (provider "cash") that covers the charges, exactly like a card payment.
    payment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("payments.id", ondelete="RESTRICT"), unique=True
    )
    unit_id: Mapped[uuid.UUID] = _fk("units")
    payer_name: Mapped[str] = mapped_column(String)
    received_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    received_by_name: Mapped[str] = mapped_column(String)  # kept even if the account is deleted
    created_at: Mapped[datetime] = _created_at()

    payment: Mapped[Payment] = relationship()
    unit: Mapped[Unit] = relationship()


class Document(Base):
    """An invoice or a receipt photo/PDF. Kept in the database so it survives server restarts."""

    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = _uuid_pk()
    condominium_id: Mapped[uuid.UUID] = _fk("condominiums")
    sha256: Mapped[str] = mapped_column(String, index=True)  # the same file twice → warning (AT15)
    filename: Mapped[str] = mapped_column(String)
    content_type: Mapped[str] = mapped_column(String)
    size: Mapped[int] = mapped_column(Integer)
    data: Mapped[bytes] = mapped_column(LargeBinary)
    uploaded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = _created_at()


class PaidFrom(enum.StrEnum):
    CASH = "CASH"  # the cash box
    ACCOUNT = "ACCOUNT"  # the condominium's bank account; does not touch the cash box


class Expense(Base):
    """Money paid out: a craftsman, a light bulb, cleaning products. Visible to every owner (FIN10)."""

    __tablename__ = "expenses"

    id: Mapped[uuid.UUID] = _uuid_pk()
    condominium_id: Mapped[uuid.UUID] = _fk("condominiums")
    amount_cents: Mapped[int] = mapped_column(Integer)
    spent_on: Mapped[date] = mapped_column(Date)
    category: Mapped[FeeCategory] = mapped_column(Enum(FeeCategory, name="FeeCategory"))
    paid_from: Mapped[PaidFrom] = mapped_column(Enum(PaidFrom, name="PaidFrom"), default=PaidFrom.CASH)
    supplier: Mapped[str] = mapped_column(String)  # company or craftsman
    eik: Mapped[str | None] = mapped_column(String)
    document_no: Mapped[str | None] = mapped_column(String)
    document_id: Mapped[uuid.UUID | None] = _fk("documents", nullable=True)
    description: Mapped[str] = mapped_column(String)
    # "Нямам документ": a reason and the craftsman's phone instead of the invoice (AT14).
    no_document: Mapped[bool] = mapped_column(Boolean)
    no_document_reason: Mapped[str | None] = mapped_column(String)
    craftsman_phone: Mapped[str | None] = mapped_column(String)
    needs_controller: Mapped[bool] = mapped_column(Boolean)  # without a document and above the limit
    # Money from the repair fund needs a decision of the general meeting.
    assembly_decision: Mapped[str | None] = mapped_column(String)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    created_by_name: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = _created_at()

    document: Mapped[Document | None] = relationship()


class ExpenseDecision(Base):
    """The controller's yes or no on an expense that waited for them. At most one per expense."""

    __tablename__ = "expense_decisions"

    id: Mapped[uuid.UUID] = _uuid_pk()
    expense_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("expenses.id", ondelete="RESTRICT"), unique=True
    )
    approved: Mapped[bool] = mapped_column(Boolean)
    decided_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    decided_by_name: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = _created_at()


class ExpenseDispute(Base):
    """An owner says an expense is wrong. Everyone in the building sees it."""

    __tablename__ = "expense_disputes"

    id: Mapped[uuid.UUID] = _uuid_pk()
    expense_id: Mapped[uuid.UUID] = _fk("expenses")
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    author_name: Mapped[str] = mapped_column(String)
    text: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = _created_at()


class Reversal(Base):
    """Cancels one receipt or one expense, with a reason (AT17). Each can be reversed only once."""

    __tablename__ = "reversals"

    id: Mapped[uuid.UUID] = _uuid_pk()
    condominium_id: Mapped[uuid.UUID] = _fk("condominiums")
    receipt_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cash_receipts.id", ondelete="RESTRICT"), unique=True
    )
    expense_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("expenses.id", ondelete="RESTRICT"), unique=True
    )
    reason: Mapped[str] = mapped_column(String)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    created_by_name: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = _created_at()


class CashCheck(Base):
    """The controller counts the cash at least once a year (ЗУЕС чл. 24, ал. 5). Rows are only added."""

    __tablename__ = "cash_checks"
    __table_args__ = (Index("cash_checks_condominium_idx", "condominium_id"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    condominium_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("condominiums.id", ondelete="CASCADE")
    )
    checked_on: Mapped[date] = mapped_column(Date)
    counted_cents: Mapped[int] = mapped_column(Integer)  # cash in the box
    book_cents: Mapped[int] = mapped_column(Integer)  # the cash book's balance when the check was saved
    result: Mapped[str] = mapped_column(String)  # OK | VIOLATION
    findings: Mapped[str | None] = mapped_column(String)  # констативен протокол, required for VIOLATION
    author_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    author_name: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = _created_at()
