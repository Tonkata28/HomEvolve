"""What the finance screens show: my fees, the manager's overview, history, reports and CSV.

Nothing here is stored separately: every number is added up from charges and confirmed payments,
so the screens can never disagree with the journal.
"""

import csv
import io
import uuid
from collections import defaultdict
from collections.abc import Collection
from datetime import date

from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings import access
from app.buildings.models import Condominium, Entrance, Occupancy, Ownership, Person, Unit
from app.config import get_settings
from app.db import local_today
from app.errors import ApiError, ErrorCode
from app.finance.charges import next_month, this_month, units_of
from app.finance.labels import CATEGORY_NAMES, unit_label
from app.finance.models import Charge, FeeCategory, FeeRule, Payment, PaymentAllocation
from app.finance.payers import payer_map, side_of
from app.finance.payments import counted, paid_by_charge
from app.finance.reminders import last_reminders
from app.finance.schemas import (
    CategoryTotalOut,
    ChargeOut,
    CollectionOut,
    CondominiumChoiceOut,
    ExpenseTotalOut,
    FeeMonthOut,
    FundOut,
    HistoryOut,
    LastPaymentOut,
    ManagementFinanceOut,
    MonthOut,
    MonthTotalOut,
    MyFinanceOut,
    PaymentRowOut,
    ReportOut,
    UnitFinanceOut,
    UnpaidUnitOut,
)

HISTORY_MONTHS = 6


class _Cash:
    """The cash module builds on this one, so it is imported only when first used (no import loop)."""

    def __getattr__(self, name: str):
        from app.cash import service

        return getattr(service, name)


cash = _Cash()


def e_decided(db: DbSession, expense_id: uuid.UUID) -> bool:
    from app.cash.models import ExpenseDecision

    return bool(db.scalar(select(exists().where(ExpenseDecision.expense_id == expense_id))))


def my_finance(db: DbSession, user: User, building_id: uuid.UUID) -> MyFinanceOut:
    """The personal view: every apartment I own or live in, in this building."""
    units = db.scalars(
        select(Unit)
        .join(Entrance, Unit.entrance_id == Entrance.id)
        .where(
            Entrance.building_id == building_id,
            or_(_active_link(Ownership, user), _active_link(Occupancy, user)),
        )
        .order_by(Entrance.sort_order, Unit.sort_order)
    ).all()
    if not units and not _managed(db, user, building_id):
        raise ApiError(404, ErrorCode.NOT_FOUND, "Building not found")
    key = get_settings().stripe_secret_key
    return MyFinanceOut(
        units=[_unit_finance(db, unit, user) for unit in units],
        test_payments=not key.startswith("sk_live_"),
    )


def my_dues(
    db: DbSession, user: User, building_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, tuple[int, bool]]:
    """What my apartments owe in each building, and whether a month is late („Актуално“).

    The same amounts as due_cents and overdue_months in my_finance, without the rest of that screen.
    """
    rows = db.execute(
        select(Entrance.building_id, Charge)
        .join(Unit, Unit.id == Charge.unit_id)
        .join(Entrance, Entrance.id == Unit.entrance_id)
        .where(
            Entrance.building_id.in_(building_ids),
            or_(_active_link(Ownership, user), _active_link(Occupancy, user)),
        )
    ).all()
    paid = paid_by_charge(db, [charge.id for _, charge in rows])
    months: dict[tuple[uuid.UUID, uuid.UUID, date], list[Charge]] = defaultdict(list)
    for building_id, charge in rows:
        months[building_id, charge.unit_id, charge.period].append(charge)
    today = local_today()
    dues: dict[uuid.UUID, tuple[int, bool]] = {}
    for (building_id, _, period), charges in months.items():
        due = sum(max(c.amount_cents - paid.get(c.id, 0), 0) for c in charges)
        if due == 0 and period != this_month():
            continue
        total, late = dues.get(building_id, (0, False))
        dues[building_id] = (total + due, late or min(c.due_date for c in charges) < today)
    return dues


def management(
    db: DbSession, user: User, building_id: uuid.UUID, condominium_id: uuid.UUID | None
) -> ManagementFinanceOut:
    condominiums = _managed(db, user, building_id)
    condominium = _pick(condominiums, condominium_id)
    month = this_month()
    charges = _charges(db, condominium.id, month)
    paid = paid_by_charge(db, [c.id for c in charges])
    totals = _category_totals(charges, paid)
    due_by_unit: dict[uuid.UUID, int] = defaultdict(int)
    for charge in charges:
        due_by_unit[charge.unit_id] += charge.amount_cents - min(paid.get(charge.id, 0), charge.amount_cents)

    return ManagementFinanceOut(
        condominium_id=condominium.id,
        condominiums=[_choice(c) for c in condominiums],
        period=month,
        due_date=min((c.due_date for c in charges), default=None),
        charged_cents=sum(t.charged_cents for t in totals),
        collected_cents=sum(t.collected_cents for t in totals),
        paid_units=sum(1 for due in due_by_unit.values() if due == 0),
        total_units=len(units_of(db, condominium.id)),
        categories=totals,
        unpaid=_overdue_units(db, condominium.id),
        has_rules=bool(
            db.scalar(
                select(
                    exists().where(
                        FeeRule.condominium_id == condominium.id,
                        or_(FeeRule.ends.is_(None), FeeRule.ends > month),
                    )
                )
            )
        ),
        next_month=next_month(month),
        next_month_charged=bool(_charges(db, condominium.id, next_month(month))),
        cash_balance_cents=cash.cash_balance(db, condominium.id),
        awaiting_controller=sum(
            1 for e in cash.expenses_of(db, condominium.id) if e.needs_controller and not e_decided(db, e.id)
        ),
    )


def history(
    db: DbSession, user: User, building_id: uuid.UUID, condominium_id: uuid.UUID | None
) -> HistoryOut:
    condominium = _pick(_managed(db, user, building_id), condominium_id)
    charges = db.scalars(select(Charge).where(Charge.condominium_id == condominium.id)).all()
    paid = paid_by_charge(db, [c.id for c in charges])
    funds = {"REPAIR": 0, "MAINTENANCE": 0}
    by_month: dict[date, list[int]] = defaultdict(lambda: [0, 0])
    for charge in charges:
        collected = min(paid.get(charge.id, 0), charge.amount_cents)
        # FIN06: the repair fund has a special purpose and is counted apart from everything else.
        funds["REPAIR" if charge.category == FeeCategory.REPAIR_FUND else "MAINTENANCE"] += collected
        by_month[charge.period][0] += charge.amount_cents
        by_month[charge.period][1] += collected
    # FIN06: spending from the repair fund comes out of the repair fund only.
    for expense in cash.expenses_of(db, condominium.id):
        funds["REPAIR" if expense.category == FeeCategory.REPAIR_FUND else "MAINTENANCE"] -= (
            expense.amount_cents
        )
    months = sorted(by_month, reverse=True)[:HISTORY_MONTHS]
    on_account = db.scalar(
        select(func.coalesce(func.sum(Payment.amount_cents), 0))
        .join(Unit, Unit.id == Payment.unit_id)
        .join(Entrance, Entrance.id == Unit.entrance_id)
        .where(Entrance.condominium_id == condominium.id, Payment.provider != "cash", counted())
    )
    return HistoryOut(
        cash_cents=cash.cash_balance(db, condominium.id),
        account_cents=int(on_account) - cash.spent_from_account(db, condominium.id),
        funds=[FundOut(fund=name, balance_cents=total) for name, total in funds.items()],
        months=[
            MonthTotalOut(period=m, charged_cents=by_month[m][0], collected_cents=by_month[m][1])
            for m in months
        ],
    )


def report(
    db: DbSession, user: User, building_id: uuid.UUID, condominium_id: uuid.UUID, month: date | None
) -> ReportOut:
    """Totals of one month. Every member of the condominium may see them (transparency, FIN07)."""
    condominium = _member_condominium(db, user, building_id, condominium_id)
    # A month with expenses but no charges yet (the new month before the fees are issued, the months
    # before the first fees) must still be selectable, or its expenses never show in a report.
    charged_months = set(
        db.scalars(select(Charge.period).where(Charge.condominium_id == condominium.id).distinct())
    )
    spent_months = {e.spent_on.replace(day=1) for e in cash.expenses_of(db, condominium.id)}
    periods = sorted(charged_months | spent_months, reverse=True)
    month = month or (periods[0] if periods else this_month())
    charges = _charges(db, condominium.id, month)
    totals = _category_totals(charges, paid_by_charge(db, [c.id for c in charges]))
    spent: dict[FeeCategory, int] = defaultdict(int)
    for expense in cash.expenses_of(db, condominium.id, month):
        spent[expense.category] += expense.amount_cents
    order = list(FeeCategory)
    return ReportOut(
        period=month,
        charged_cents=sum(t.charged_cents for t in totals),
        collected_cents=sum(t.collected_cents for t in totals),
        categories=totals,
        expenses_cents=sum(spent.values()),
        expenses=[
            ExpenseTotalOut(category=c, amount_cents=a)
            for c, a in sorted(spent.items(), key=lambda i: order.index(i[0]))
        ],
        periods=periods,
    )


def report_csv(
    db: DbSession, user: User, building_id: uuid.UUID, condominium_id: uuid.UUID, month: date
) -> str:
    """Per apartment and category. Manager only: residents never see a list of others' debts (REG04)."""
    condominium = _pick(_managed(db, user, building_id), condominium_id)
    charges = _charges(db, condominium.id, month)
    paid = paid_by_charge(db, [c.id for c in charges])
    out = io.StringIO()
    # Semicolons and a BOM: Excel in Bulgarian settings opens it correctly with a double click.
    out.write("﻿")
    writer = csv.writer(out, delimiter=";")
    writer.writerow(["Апартамент", "Категория", "Начислено", "Платено", "Остатък"])
    for charge in sorted(charges, key=lambda c: (c.unit.entrance.sort_order, c.unit.sort_order, c.category)):
        collected = min(paid.get(charge.id, 0), charge.amount_cents)
        writer.writerow(
            [
                unit_label(charge.unit, charge.unit.entrance),
                CATEGORY_NAMES[charge.category],
                _euro(charge.amount_cents),
                _euro(collected),
                _euro(charge.amount_cents - collected),
            ]
        )
    return out.getvalue()


def _unit_finance(db: DbSession, unit: Unit, viewer: User | None = None) -> UnitFinanceOut:
    entrance = db.get(Entrance, unit.entrance_id)
    payers = payer_map(db, unit.id)
    side = side_of(db, viewer, unit.id) if payers else None
    charges = db.scalars(select(Charge).where(Charge.unit_id == unit.id).order_by(Charge.category)).all()
    paid = paid_by_charge(db, [c.id for c in charges])
    today = local_today()

    by_month: dict[date, list[Charge]] = defaultdict(list)
    for charge in charges:
        by_month[charge.period].append(charge)
    months = []
    for period in sorted(by_month, reverse=True):
        items = [
            ChargeOut(
                id=c.id,
                category=c.category,
                amount_cents=c.amount_cents,
                paid_cents=min(paid.get(c.id, 0), c.amount_cents),
                due_cents=max(c.amount_cents - paid.get(c.id, 0), 0),
                payer=payers[c.category] if payers else None,
            )
            for c in by_month[period]
        ]
        due = sum(i.due_cents for i in items)
        if due == 0 and period != this_month():
            continue  # paid months drop out; the current one stays, to show "Всичко е платено"
        due_date = min(c.due_date for c in by_month[period])
        months.append(
            MonthOut(period=period, due_date=due_date, overdue=due_date < today, due_cents=due, items=items)
        )

    last = db.scalar(
        select(Payment).where(Payment.unit_id == unit.id, counted()).order_by(Payment.confirmed_at.desc())
    )
    return UnitFinanceOut(
        unit_id=unit.id,
        unit_label=unit_label(unit, entrance),
        condominium_id=entrance.condominium_id,
        due_cents=sum(m.due_cents for m in months),
        overdue_months=sum(1 for m in months if m.overdue),
        months=months,
        last_payment=LastPaymentOut(amount_cents=last.amount_cents, confirmed_at=last.confirmed_at)
        if last and last.confirmed_at
        else None,
        collection=_collection(db, entrance.condominium_id),
        payments=_payments(db, unit.id),
        history=_history(charges),
        my_side=side,
        my_due_cents=sum(i.due_cents for m in months for i in m.items if side is None or i.payer == side),
    )


PAYMENT_ROWS = 12  # a year of monthly fees


def _payments(db: DbSession, unit_id: uuid.UUID) -> list[PaymentRowOut]:
    """The unit's confirmed payments, card and cash alike, with the months each one covered."""
    rows = db.scalars(
        select(Payment)
        .where(Payment.unit_id == unit_id, counted(), Payment.confirmed_at.is_not(None))
        .order_by(Payment.confirmed_at.desc())
        .limit(PAYMENT_ROWS)
    ).all()
    periods: dict[uuid.UUID, set[date]] = defaultdict(set)
    if rows:
        for payment_id, period in db.execute(
            select(PaymentAllocation.payment_id, Charge.period)
            .join(Charge, Charge.id == PaymentAllocation.charge_id)
            .where(PaymentAllocation.payment_id.in_([p.id for p in rows]))
        ):
            periods[payment_id].add(period)
    return [
        PaymentRowOut(
            id=p.id,
            amount_cents=p.amount_cents,
            confirmed_at=p.confirmed_at,
            method="CASH" if p.provider == "cash" else "CARD",
            periods=sorted(periods[p.id]),
        )
        for p in rows
    ]


HISTORY_MONTHS = 6


def _history(charges: list[Charge]) -> list[FeeMonthOut]:
    """Charged per month over the last six months, oldest first (current month included)."""
    months = [this_month()]
    for _ in range(HISTORY_MONTHS - 1):
        first = months[0]
        months.insert(
            0, date(first.year - 1, 12, 1) if first.month == 1 else date(first.year, first.month - 1, 1)
        )
    totals: dict[date, int] = defaultdict(int)
    for charge in charges:
        totals[charge.period] += charge.amount_cents
    return [FeeMonthOut(period=m, charged_cents=totals.get(m, 0)) for m in months]


def _collection(db: DbSession, condominium_id: uuid.UUID) -> CollectionOut:
    charges = _charges(db, condominium_id, this_month())
    paid = paid_by_charge(db, [c.id for c in charges])
    due_by_unit: dict[uuid.UUID, int] = defaultdict(int)
    for charge in charges:
        due_by_unit[charge.unit_id] += max(charge.amount_cents - paid.get(charge.id, 0), 0)
    return CollectionOut(
        paid_units=sum(1 for due in due_by_unit.values() if due == 0),
        total_units=len(units_of(db, condominium_id)),
    )


def unit_debt(db: DbSession, unit_id: uuid.UUID) -> int:
    """What a unit still owes after the due dates (the same rule as the unpaid list)."""
    charges = db.scalars(
        select(Charge).where(Charge.unit_id == unit_id, Charge.due_date < local_today())
    ).all()
    paid = paid_by_charge(db, [c.id for c in charges])
    return sum(max(c.amount_cents - paid.get(c.id, 0), 0) for c in charges)


def _overdue_units(db: DbSession, condominium_id: uuid.UUID) -> list[UnpaidUnitOut]:
    """Apartments with money left after the due date, largest debt first."""
    today = local_today()
    charges = db.scalars(
        select(Charge).where(Charge.condominium_id == condominium_id, Charge.due_date < today)
    ).all()
    paid = paid_by_charge(db, [c.id for c in charges])
    debts: dict[uuid.UUID, dict[date, int]] = defaultdict(lambda: defaultdict(int))
    units: dict[uuid.UUID, Unit] = {}
    for charge in charges:
        due = charge.amount_cents - paid.get(charge.id, 0)
        if due > 0:
            debts[charge.unit_id][charge.period] += due
            units[charge.unit_id] = charge.unit
    reminded = last_reminders(db, list(debts))
    result = [
        UnpaidUnitOut(
            unit_id=unit_id,
            unit_number=units[unit_id].number,
            unit_label=unit_label(units[unit_id], units[unit_id].entrance),
            months=sorted(months),
            due_cents=sum(months.values()),
            last_reminded_at=reminded.get(unit_id),
        )
        for unit_id, months in debts.items()
    ]
    return sorted(result, key=lambda u: (-u.due_cents, u.unit_label))


def _charges(db: DbSession, condominium_id: uuid.UUID, month: date) -> list[Charge]:
    return list(
        db.scalars(select(Charge).where(Charge.condominium_id == condominium_id, Charge.period == month))
    )


def _category_totals(charges: list[Charge], paid: dict[uuid.UUID, int]) -> list[CategoryTotalOut]:
    totals: dict[FeeCategory, list[int]] = defaultdict(lambda: [0, 0])
    for charge in charges:
        totals[charge.category][0] += charge.amount_cents
        totals[charge.category][1] += min(paid.get(charge.id, 0), charge.amount_cents)
    order = list(FeeCategory)
    return [
        CategoryTotalOut(category=category, charged_cents=charged, collected_cents=collected)
        for category, (charged, collected) in sorted(totals.items(), key=lambda item: order.index(item[0]))
    ]


def _managed(db: DbSession, user: User, building_id: uuid.UUID) -> list[Condominium]:
    condominiums = db.scalars(
        select(Condominium).where(Condominium.building_id == building_id).order_by(Condominium.created_at)
    ).all()
    return [c for c in condominiums if access.is_manager(db, user, c.id)]


def _pick(condominiums: list[Condominium], condominium_id: uuid.UUID | None) -> Condominium:
    for condominium in condominiums:
        if condominium_id is None or condominium.id == condominium_id:
            return condominium
    # Not a manager here: the same answer as for a building that does not exist.
    raise ApiError(404, ErrorCode.NOT_FOUND, "Building not found")


def _member_condominium(
    db: DbSession, user: User, building_id: uuid.UUID, condominium_id: uuid.UUID
) -> Condominium:
    condominium = db.get(Condominium, condominium_id)
    if condominium is None or condominium.building_id != building_id:
        raise ApiError(404, ErrorCode.NOT_FOUND, "Building not found")
    if access.is_manager(db, user, condominium.id):
        return condominium
    member = db.scalar(
        select(
            exists()
            .where(Unit.entrance_id == Entrance.id, Entrance.condominium_id == condominium.id)
            .where(or_(_active_link(Ownership, user, Unit.id), _active_link(Occupancy, user, Unit.id)))
        )
    )
    if not member:
        raise ApiError(404, ErrorCode.NOT_FOUND, "Building not found")
    return condominium


def _active_link(table: type[Ownership] | type[Occupancy], user: User, unit_id=Unit.id):
    """'This user currently owns (or lives in) the unit', as a condition for a query."""
    return exists().where(
        table.unit_id == unit_id,
        table.ended_at.is_(None),
        table.person_id == Person.id,
        Person.user_id == user.id,
    )


def _choice(condominium: Condominium) -> CondominiumChoiceOut:
    names = [e.name for e in condominium.entrances]
    together = condominium.building.management_mode == "TOGETHER"
    label = "Цялата сграда" if together else "Вход " + ", ".join(names)
    return CondominiumChoiceOut(id=condominium.id, label=label)


def _euro(cents: int) -> str:
    return f"{cents // 100},{cents % 100:02d}"
