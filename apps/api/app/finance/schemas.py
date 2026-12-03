"""Request and response shapes of the finance endpoints. Money is always whole cents."""

import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BeforeValidator, Field, field_validator
from pydantic_core import PydanticCustomError

from app.auth.schemas import CamelModel
from app.finance.models import FeeBasis, FeeCategory, FeePayer, PaymentStatus

MAX_AMOUNT_CENTS = 10_000_000  # 100 000 €: far above any monthly fee, stops typing mistakes


def _decision(value: object) -> str:
    text = " ".join(str(value or "").split())
    if len(text) < 3:
        raise PydanticCustomError("invalid", "Посочи решението на общото събрание")
    if len(text) > 200:
        raise PydanticCustomError("invalid", "До 200 знака")
    return text


class FeeRuleIn(CamelModel):
    category: FeeCategory
    basis: FeeBasis
    amount_cents: int = Field(gt=0, le=MAX_AMOUNT_CENTS)
    due_day: int = Field(default=10, ge=1, le=28)  # 28: every month has that day
    starts: date
    # Required: how fees are split and how much they are is decided by the general meeting
    # (ЗУЕС чл. 11, ал. 1, т. 5 и чл. 17, ал. 2, т. 8); the manager only enters that decision.
    decision: Annotated[str, BeforeValidator(_decision)]
    unit_amounts: list["UnitAmountIn"] | None = None  # for CUSTOM: every unit's monthly amount

    @field_validator("starts")
    @classmethod
    def first_of_month(cls, value: date) -> date:
        if value.day != 1:
            raise PydanticCustomError("invalid", "Правилото започва от първо число на месеца")
        return value


class UnitAmountIn(CamelModel):
    unit_id: uuid.UUID
    amount_cents: int = Field(ge=0, le=MAX_AMOUNT_CENTS)


class FeeRuleOut(CamelModel):
    id: uuid.UUID
    category: FeeCategory
    basis: FeeBasis
    amount_cents: int
    due_day: int
    starts: date
    ends: date | None
    decision: str | None = None
    unit_amounts: dict[str, int] = {}  # unit id → cents, for CUSTOM
    counts_animals: bool = False  # PER_PERSON in a category of ЗУЕС чл. 51, ал. 7


class GenerateIn(CamelModel):
    month: date


class GeneratedOut(CamelModel):
    created: int


class ChargeOut(CamelModel):
    id: uuid.UUID
    category: FeeCategory
    amount_cents: int
    paid_cents: int
    due_cents: int
    # Of a rented unit: who of the two pays it under their lease. None when the unit is not shared.
    payer: FeePayer | None = None


class MonthOut(CamelModel):
    period: date
    due_date: date
    overdue: bool
    due_cents: int
    items: list[ChargeOut]


class LastPaymentOut(CamelModel):
    amount_cents: int
    confirmed_at: datetime


class PaymentRowOut(CamelModel):
    """One line of „Плащания и разписки“: what the owner paid, when, how, and for which months."""

    id: uuid.UUID
    amount_cents: int
    confirmed_at: datetime
    method: Literal["CARD", "CASH"]
    periods: list[date]  # the months the payment covered, oldest first


class CollectionOut(CamelModel):
    """How many apartments of the condominium have paid this month (the progress bar)."""

    paid_units: int
    total_units: int


class FeeMonthOut(CamelModel):
    period: date  # first day of the month
    charged_cents: int  # everything charged to the unit for that month, paid or not


class UnitFinanceOut(CamelModel):
    unit_id: uuid.UUID
    unit_label: str  # "Ап. 7 · Вход А"
    condominium_id: uuid.UUID
    due_cents: int
    overdue_months: int
    months: list[MonthOut]  # the current month and unpaid older ones, newest first
    last_payment: LastPaymentOut | None
    payments: list[PaymentRowOut] = []  # the newest first, at most PAYMENT_ROWS
    collection: CollectionOut
    # The last six months up to the current one, oldest first, for the "Месечни такси" chart.
    # A month without charges is 0, so a gap shows as a gap and not as a straight line.
    history: list[FeeMonthOut]
    # Of a rented unit, the viewer's side and the part of due_cents that is theirs. Without a split
    # (or for family and the manager) my_side is None and my_due_cents equals due_cents.
    my_side: FeePayer | None = None
    my_due_cents: int = 0


class MyFinanceOut(CamelModel):
    units: list[UnitFinanceOut]
    # True with Stripe test keys (or the local stand-in): the pay screen then says it is a test,
    # so whoever tries the demo knows no real money moves (the test card is in the documentation).
    test_payments: bool = False


class PaymentIn(CamelModel):
    unit_id: uuid.UUID
    charge_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)
    # Where the app runs (the site or the Android app); checked against the allowed list.
    return_origin: str | None = Field(default=None, max_length=200)


class CheckoutOut(CamelModel):
    payment_id: uuid.UUID
    checkout_url: str


class PaymentOut(CamelModel):
    id: uuid.UUID
    status: PaymentStatus
    amount_cents: int
    unit_id: uuid.UUID
    building_id: uuid.UUID
    confirmed_at: datetime | None


class CondominiumChoiceOut(CamelModel):
    id: uuid.UUID
    label: str  # "Цялата сграда" or "Вход Б"


class CategoryTotalOut(CamelModel):
    category: FeeCategory
    charged_cents: int
    collected_cents: int


class UnpaidUnitOut(CamelModel):
    unit_id: uuid.UUID
    unit_number: str
    unit_label: str
    months: list[date]
    due_cents: int
    last_reminded_at: datetime | None = None  # „Напомни“: at most once a day


class RemindedOut(CamelModel):
    reminded_at: datetime


class ManagementFinanceOut(CamelModel):
    condominium_id: uuid.UUID
    condominiums: list[CondominiumChoiceOut]  # every condominium I manage in this building
    period: date
    due_date: date | None
    charged_cents: int
    collected_cents: int
    paid_units: int
    total_units: int
    categories: list[CategoryTotalOut]
    unpaid: list[UnpaidUnitOut]
    has_rules: bool
    next_month: date
    next_month_charged: bool
    cash_balance_cents: int
    awaiting_controller: int  # expenses without a document waiting for the controller


class FundOut(CamelModel):
    fund: str  # "REPAIR" (special purpose, FIN06) or "MAINTENANCE" (everything else)
    balance_cents: int


class MonthTotalOut(CamelModel):
    period: date
    charged_cents: int
    collected_cents: int


class HistoryOut(CamelModel):
    funds: list[FundOut]
    months: list[MonthTotalOut]
    # Where the same money is: cash in the cash book, and card payments, which go to the
    # condominium's bank account (in the demo, Stripe's test mode). Together they equal the funds.
    cash_cents: int = 0
    account_cents: int = 0


class ExpenseTotalOut(CamelModel):
    category: FeeCategory
    amount_cents: int


class ReportOut(CamelModel):
    period: date
    charged_cents: int
    collected_cents: int
    categories: list[CategoryTotalOut]
    expenses_cents: int
    expenses: list[ExpenseTotalOut]  # by category; reversed expenses do not count
    periods: list[date]  # months that have charges, for the month picker


class BasisChangeIn(CamelModel):
    """„Общо правило“: one way of splitting for the chosen categories (ЗУЕС чл. 51, ал. 9)."""

    basis: Literal["PER_UNIT", "SPLIT_EQUALLY", "PER_PERSON", "BY_IDEAL_PARTS"]
    categories: list[FeeCategory] = Field(min_length=1)
    decision: Annotated[str, BeforeValidator(_decision)]
    apply: bool = False  # False: only show what would change


class UnitAmountOut(CamelModel):
    unit: str
    amount_cents: int


class BasisChangeRowOut(CamelModel):
    category: FeeCategory
    old_basis: FeeBasis
    old_amount_cents: int
    new_amount_cents: int
    starts: date
    units: list[UnitAmountOut]


class BasisChangeOut(CamelModel):
    changes: list[BasisChangeRowOut]
    applied: bool


FeeRuleIn.model_rebuild()


class FeePayerOut(CamelModel):
    category: FeeCategory
    payer: FeePayer


class FeePayersOut(CamelModel):
    """„Кой какво плаща“ of a rented unit. Without an owner and a tenant in the app, applies is False."""

    applies: bool
    can_edit: bool  # the owner only: it is their lease
    payers: list[FeePayerOut]


class FeePayersIn(CamelModel):
    payers: Annotated[list[FeePayerOut], Field(min_length=1, max_length=len(FeeCategory))]
