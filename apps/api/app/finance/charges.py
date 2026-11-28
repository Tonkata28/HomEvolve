"""Fee rules and monthly charges (FIN01–FIN03).

A rule says "category X costs Y from month Z". Once a month every active rule becomes one
charge per apartment. Running the generation twice changes nothing: the database refuses a
second charge for the same apartment, rule and month (AT03).
"""

import logging
import uuid
from datetime import date, timedelta

from sqlalchemy import exists, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings import access
from app.buildings.models import Building, Condominium, CondominiumStatus, Entrance, Unit
from app.db import utcnow
from app.errors import ApiError, ErrorCode
from app.finance.models import Charge, FeeBasis, FeeRule, JournalEntry, JournalKind
from app.finance.schemas import FeeRuleIn, FeeRuleOut

logger = logging.getLogger("homevolve.finance")

# A month charged after its due day (e.g. fees set up on the 18th) gets this much time to pay.
LATE_CHARGE_GRACE = timedelta(days=10)


def this_month() -> date:
    return utcnow().date().replace(day=1)


def next_month(month: date) -> date:
    return date(month.year + month.month // 12, month.month % 12 + 1, 1)


def units_of(db: DbSession, condominium_id: uuid.UUID) -> list[Unit]:
    """The apartments of a condominium, in the order of the house book."""
    return list(
        db.scalars(
            select(Unit)
            .join(Entrance, Unit.entrance_id == Entrance.id)
            .where(Entrance.condominium_id == condominium_id)
            .order_by(Entrance.sort_order, Unit.sort_order)
        )
    )


def amounts_for(rule: FeeRule, unit_count: int, shares: list[float] | None = None) -> list[int]:
    """What each apartment pays under the rule, in cents.

    A total split equally rarely divides exactly: 100,00 € between 3 apartments is 33,34 + 33,33 + 33,33.
    The leftover cents go one each to the first apartments, so the parts always add up to the total.
    By ideal parts, each unit gets total × its share / all shares, rounded down; the cents left over
    go to the units with the largest remainders. A unit without ideal parts pays nothing here.
    """
    if rule.basis == FeeBasis.PER_UNIT:
        return [rule.amount_cents] * unit_count
    if rule.basis == FeeBasis.BY_IDEAL_PARTS:
        weights = [max(s or 0.0, 0.0) for s in (shares or [0.0] * unit_count)]
        whole = sum(weights)
        if whole <= 0:
            return [0] * unit_count
        exact = [rule.amount_cents * w / whole for w in weights]
        amounts = [int(e) for e in exact]
        leftover = rule.amount_cents - sum(amounts)
        for i in sorted(range(unit_count), key=lambda i: exact[i] - amounts[i], reverse=True)[:leftover]:
            amounts[i] += 1
        return amounts
    base, leftover = divmod(rule.amount_cents, unit_count)
    return [base + 1 if i < leftover else base for i in range(unit_count)]


def active_rules(db: DbSession, condominium_id: uuid.UUID, month: date) -> list[FeeRule]:
    return list(
        db.scalars(
            select(FeeRule)
            .where(
                FeeRule.condominium_id == condominium_id,
                FeeRule.starts <= month,
                (FeeRule.ends.is_(None)) | (FeeRule.ends > month),
            )
            .order_by(FeeRule.category)
        )
    )


def generate_month(db: DbSession, condominium_id: uuid.UUID, month: date) -> int:
    """Creates the month's charges that do not exist yet. Returns how many were new. Does not commit."""
    units = units_of(db, condominium_id)
    if not units:
        return 0
    created = 0
    today = utcnow().date()
    for rule in active_rules(db, condominium_id, month):
        due_date = month.replace(day=rule.due_day)
        if month == this_month() and due_date < today:
            # Nobody can be late for a charge that did not exist yet.
            due_date = today + LATE_CHARGE_GRACE
        rows = [
            {
                "id": uuid.uuid4(),
                "condominium_id": condominium_id,
                "unit_id": unit.id,
                "fee_rule_id": rule.id,
                "category": rule.category,
                "period": month,
                "due_date": due_date,
                "amount_cents": amount,
            }
            for unit, amount in zip(
                units,
                amounts_for(rule, len(units), [float(u.ideal_parts or 0) for u in units]),
                strict=True,
            )
            if amount > 0
        ]
        if not rows:
            continue  # by ideal parts with none entered: nothing to charge
        # ON CONFLICT DO NOTHING: rows that already exist are skipped, and RETURNING lists only the new ones.
        inserted = db.execute(
            insert(Charge)
            .values(rows)
            .on_conflict_do_nothing(constraint="charges_once_per_month")
            .returning(Charge.id, Charge.unit_id, Charge.category, Charge.amount_cents)
        ).all()
        for charge_id, unit_id, category, amount in inserted:
            db.add(
                JournalEntry(
                    condominium_id=condominium_id,
                    unit_id=unit_id,
                    kind=JournalKind.CHARGE,
                    category=category,
                    amount_cents=amount,
                    charge_id=charge_id,
                )
            )
        created += len(inserted)
    return created


def generate_current_month(db: DbSession) -> int:
    """Run at start-up: charges this month for every condominium that is not frozen by a dispute."""
    month = this_month()
    condominium_ids = db.scalars(
        select(Condominium.id)
        .join(Building, Building.id == Condominium.building_id)
        .where(
            Condominium.status != CondominiumStatus.DISPUTED,
            Building.deleted_at.is_(None),  # a deleted building is never charged again
            exists().where(FeeRule.condominium_id == Condominium.id),
        )
    ).all()
    created = sum(generate_month(db, condominium_id, month) for condominium_id in condominium_ids)
    db.commit()
    if created:
        logger.info("Created %d charges for %s", created, month.isoformat())
    return created


def generate_for_manager(db: DbSession, user: User, condominium_id: uuid.UUID, month: date) -> int:
    """The "Начисления за <месец>" button: this month or the next one, never further."""
    _require_manager(db, user, condominium_id)
    if month not in (this_month(), next_month(this_month())):
        raise _invalid("month", "Може да се начисли само текущият или следващият месец")
    created = generate_month(db, condominium_id, month)
    db.commit()
    return created


def list_rules(db: DbSession, user: User, condominium_id: uuid.UUID) -> list[FeeRuleOut]:
    """Rules in force now or later; ended ones stay in the database as history."""
    _require_manager(db, user, condominium_id)
    month = this_month()
    rules = db.scalars(
        select(FeeRule)
        .where(FeeRule.condominium_id == condominium_id, (FeeRule.ends.is_(None)) | (FeeRule.ends > month))
        .order_by(FeeRule.category, FeeRule.starts)
    ).all()
    return [_rule_out(rule) for rule in rules]


def save_rule(db: DbSession, user: User, condominium_id: uuid.UUID, data: FeeRuleIn) -> FeeRuleOut:
    """Adds a rule or changes one. A change is a new version: the old rule ends where the new one starts."""
    _require_manager(db, user, condominium_id)
    starts = data.starts
    earliest = _earliest_change(db, condominium_id, data.category)
    if starts < earliest:
        raise _invalid(
            "starts", "Таксите за този месец вече са начислени. Промяната може да важи от следващия"
        )

    for old in db.scalars(
        select(FeeRule).where(
            FeeRule.condominium_id == condominium_id,
            FeeRule.category == data.category,
            (FeeRule.ends.is_(None)) | (FeeRule.ends > starts),
        )
    ):
        if old.starts >= starts:
            # A planned rule that never charged anything is simply replaced.
            if _has_charges(db, old.id):
                raise _invalid("starts", "Има по-нова версия на това перо, която вече е начислявана")
            db.delete(old)
        else:
            old.ends = starts

    if data.basis == FeeBasis.BY_IDEAL_PARTS:
        missing = [u.number for u in units_of(db, condominium_id) if not u.ideal_parts]
        if missing:
            shown = ", ".join(missing[:5]) + ("…" if len(missing) > 5 else "")
            raise _invalid("basis", f"Попълни идеалните части на всички обекти. Липсват за ап. {shown}")
    rule = FeeRule(
        condominium_id=condominium_id,
        category=data.category,
        basis=data.basis,
        amount_cents=data.amount_cents,
        due_day=data.due_day,
        starts=starts,
        created_by_id=user.id,
    )
    db.add(rule)
    db.flush()
    if starts == this_month():
        # A rule for the current month is charged right away, not at the next restart.
        generate_month(db, condominium_id, starts)
    db.commit()
    return _rule_out(rule)


def stop_rule(db: DbSession, user: User, rule_id: uuid.UUID) -> None:
    """Stops a category from the earliest month that is not charged yet. Charged months stay."""
    rule = db.get(FeeRule, rule_id)
    if rule is None:
        raise ApiError(404, ErrorCode.NOT_FOUND, "Rule not found")
    _require_manager(db, user, rule.condominium_id)
    ends = max(_earliest_change(db, rule.condominium_id, rule.category), rule.starts)
    if ends == rule.starts and not _has_charges(db, rule.id):
        db.delete(rule)
    elif rule.ends is None or rule.ends > ends:
        rule.ends = ends
    db.commit()


def require_not_disputed(db: DbSession, condominium_id: uuid.UUID) -> None:
    condominium = db.get(Condominium, condominium_id)
    if condominium is not None and condominium.status == CondominiumStatus.DISPUTED:
        # Two people claim to manage this entrance; money matters wait until it is settled.
        raise ApiError(409, ErrorCode.FORBIDDEN, "Finances are frozen while the manager role is disputed")


def _require_manager(db: DbSession, user: User, condominium_id: uuid.UUID) -> None:
    if not access.is_manager(db, user, condominium_id):
        raise ApiError(404, ErrorCode.NOT_FOUND, "Condominium not found")
    require_not_disputed(db, condominium_id)


def _earliest_change(db: DbSession, condominium_id: uuid.UUID, category: str) -> date:
    """This month, unless the category is already charged for it; then the next month."""
    month = this_month()
    charged = db.scalar(
        select(
            exists().where(
                Charge.condominium_id == condominium_id, Charge.category == category, Charge.period >= month
            )
        )
    )
    if not charged:
        return month
    latest = db.scalar(
        select(Charge.period)
        .where(Charge.condominium_id == condominium_id, Charge.category == category)
        .order_by(Charge.period.desc())
    )
    return next_month(latest or month)


def _has_charges(db: DbSession, rule_id: uuid.UUID) -> bool:
    return bool(db.scalar(select(exists().where(Charge.fee_rule_id == rule_id))))


def _invalid(field: str, message: str) -> ApiError:
    return ApiError(400, ErrorCode.VALIDATION_FAILED, "Invalid fee rule", {field: message})


def _rule_out(rule: FeeRule) -> FeeRuleOut:
    return FeeRuleOut(
        id=rule.id,
        category=rule.category,
        basis=rule.basis,
        amount_cents=rule.amount_cents,
        due_day=rule.due_day,
        starts=rule.starts,
        ends=rule.ends,
    )
