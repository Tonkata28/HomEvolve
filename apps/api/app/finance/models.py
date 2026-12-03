"""Tables for fees, monthly charges, payments and the finance journal.

All money is stored as whole euro cents (1234 means 12,34 €), never as a float, so sums are exact.

    fee rule  ── one per category and condominium, valid from a month (and maybe until one)
    charge    ── what one apartment owes for one rule in one month
    payment   ── money a person sent through the payment provider
    allocation── which charges a payment covers, and how much of each
    journal   ── an append-only log of every charge and payment
"""

import enum
import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, Enum, ForeignKey, Index, Integer, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import Timestamp
from app.buildings.models import Unit, _created_at, _uuid_pk
from app.db import Base


class FeeCategory(enum.StrEnum):
    """FIN01. The repair fund is money with a special purpose, kept apart from the rest."""

    CLEANING = "CLEANING"
    ELECTRICITY = "ELECTRICITY"
    ELEVATOR = "ELEVATOR"
    MANAGEMENT = "MANAGEMENT"
    MAINTENANCE = "MAINTENANCE"
    REPAIR_FUND = "REPAIR_FUND"
    EXTRA = "EXTRA"


class FeeBasis(enum.StrEnum):
    """FIN02. How a rule turns into amounts per apartment."""

    PER_UNIT = "PER_UNIT"  # every apartment pays the amount
    SPLIT_EQUALLY = "SPLIT_EQUALLY"  # the amount is a total, divided between the apartments
    # The total divided by the ideal parts of each unit (ЗУЕС чл. 6, ал. 1, т. 9: repairs of common parts).
    BY_IDEAL_PARTS = "BY_IDEAL_PARTS"
    # The total divided by the people who live there (ЗУЕС чл. 51, ал. 1); see buildings/dossier.py.
    PER_PERSON = "PER_PERSON"
    # A plan the general meeting set: an amount for each unit (fee_rule_amounts).
    CUSTOM = "CUSTOM"


class PaymentStatus(enum.StrEnum):
    """FIN04: created → confirmed, or created → failed."""

    CREATED = "CREATED"
    CONFIRMED = "CONFIRMED"
    FAILED = "FAILED"


class JournalKind(enum.StrEnum):
    CHARGE = "CHARGE"
    PAYMENT = "PAYMENT"
    REVERSAL = "REVERSAL"  # a cancelled cash receipt: the charges it paid are owed again


class FeeRule(Base):
    __tablename__ = "fee_rules"

    id: Mapped[uuid.UUID] = _uuid_pk()
    condominium_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("condominiums.id", ondelete="CASCADE"), index=True
    )
    category: Mapped[FeeCategory] = mapped_column(Enum(FeeCategory, name="FeeCategory"))
    basis: Mapped[FeeBasis] = mapped_column(Enum(FeeBasis, name="FeeBasis"))
    amount_cents: Mapped[int] = mapped_column(Integer)
    due_day: Mapped[int] = mapped_column(Integer)  # pay by this day of the month
    # Valid from the first day of `starts` until the day before `ends` (both are 1st of a month).
    starts: Mapped[date] = mapped_column(Date)
    ends: Mapped[date | None] = mapped_column(Date)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    # The general meeting decides how fees are split (ЗУЕС чл. 11, т. 5; чл. 17, ал. 2, т. 8);
    # the manager only enters it. E.g. "Решение на ОС от 12.03.2026, т. 3".
    decision: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = _created_at()


class FeeRuleAmount(Base):
    """For a CUSTOM rule: what one unit pays each month."""

    __tablename__ = "fee_rule_amounts"
    __table_args__ = (CheckConstraint("amount_cents >= 0", name="fee_rule_amounts_not_negative"),)

    fee_rule_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fee_rules.id", ondelete="CASCADE"), primary_key=True
    )
    unit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("units.id", ondelete="CASCADE"), primary_key=True
    )
    amount_cents: Mapped[int] = mapped_column(Integer)


class Charge(Base):
    __tablename__ = "charges"
    # AT03: the same rule cannot charge the same apartment twice for the same month.
    __table_args__ = (UniqueConstraint("unit_id", "fee_rule_id", "period", name="charges_once_per_month"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    condominium_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("condominiums.id", ondelete="CASCADE"), index=True
    )
    unit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("units.id", ondelete="CASCADE"), index=True
    )
    fee_rule_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fee_rules.id", ondelete="RESTRICT")
    )
    category: Mapped[FeeCategory] = mapped_column(Enum(FeeCategory, name="FeeCategory"))
    period: Mapped[date] = mapped_column(Date)  # first day of the month
    due_date: Mapped[date] = mapped_column(Date)
    amount_cents: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = _created_at()

    unit: Mapped[Unit] = relationship()


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[uuid.UUID] = _uuid_pk()
    unit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("units.id", ondelete="RESTRICT"), index=True
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    amount_cents: Mapped[int] = mapped_column(Integer)
    status: Mapped[PaymentStatus] = mapped_column(Enum(PaymentStatus, name="PaymentStatus"))
    provider: Mapped[str] = mapped_column(String)  # "stripe", or "fake" in tests and local development
    # The provider's id for this payment (Stripe Checkout Session). Unique: one session, one payment.
    provider_ref: Mapped[str | None] = mapped_column(String, unique=True)
    created_at: Mapped[datetime] = _created_at()
    confirmed_at: Mapped[datetime | None] = mapped_column(Timestamp)

    allocations: Mapped[list["PaymentAllocation"]] = relationship(back_populates="payment")


class PaymentAllocation(Base):
    __tablename__ = "payment_allocations"
    __table_args__ = (UniqueConstraint("payment_id", "charge_id"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    payment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("payments.id", ondelete="CASCADE"), index=True
    )
    charge_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("charges.id", ondelete="RESTRICT"), index=True
    )
    amount_cents: Mapped[int] = mapped_column(Integer)

    payment: Mapped[Payment] = relationship(back_populates="allocations")
    charge: Mapped[Charge] = relationship()


class JournalEntry(Base):
    """FIN05. Rows are only ever added, never changed or deleted; a correction is a new row."""

    __tablename__ = "journal_entries"
    __table_args__ = (
        Index("journal_condominium_idx", "condominium_id", "created_at"),
        # AT05: a payment is written into the journal at most once per charge it covers.
        Index(
            "journal_payment_once_idx",
            "payment_id",
            "charge_id",
            unique=True,
            postgresql_where=text("kind = 'PAYMENT'"),
        ),
        Index("journal_charge_once_idx", "charge_id", unique=True, postgresql_where=text("kind = 'CHARGE'")),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    condominium_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("condominiums.id", ondelete="RESTRICT")
    )
    unit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("units.id", ondelete="RESTRICT")
    )
    kind: Mapped[JournalKind] = mapped_column(Enum(JournalKind, name="JournalKind"))
    category: Mapped[FeeCategory] = mapped_column(Enum(FeeCategory, name="FeeCategory"))
    amount_cents: Mapped[int] = mapped_column(Integer)
    charge_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("charges.id", ondelete="RESTRICT")
    )
    payment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("payments.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = _created_at()


class FeePayer(enum.StrEnum):
    """Who of the two pays a category of a rented unit. For the condominium the unit owes it all."""

    OWNER = "OWNER"
    TENANT = "TENANT"


class UnitFeePayer(Base):
    """The owner's choice for one category of a rented unit (their lease, not the condominium's).

    Only changes from the default are stored: see app/finance/payers.py for the default.
    """

    __tablename__ = "unit_fee_payers"

    unit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("units.id", ondelete="CASCADE"), primary_key=True
    )
    category: Mapped[FeeCategory] = mapped_column(Enum(FeeCategory, name="FeeCategory"), primary_key=True)
    payer: Mapped[FeePayer] = mapped_column(Enum(FeePayer, name="FeePayer"))
    updated_at: Mapped[datetime] = _created_at()
