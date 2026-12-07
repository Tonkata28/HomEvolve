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
from sqlalchemy.orm import object_session

from app.auth.models import User
from app.buildings import access
from app.buildings.dossier import headcount
from app.buildings.models import Building, Condominium, CondominiumStatus, Entrance, Unit
from app.db import local_today
from app.errors import ApiError, ErrorCode
from app.finance.models import (
    Charge,
    FeeBasis,
    FeeCategory,
    FeeRule,
    FeeRuleAmount,
    JournalEntry,
    JournalKind,
)
from app.finance.schemas import (
    BasisChangeIn,
    BasisChangeOut,
    BasisChangeRowOut,
    FeeRuleIn,
    FeeRuleOut,
    UnitAmountOut,
)
from app.notifications import service as notifications

logger = logging.getLogger("homevolve.finance")

# A month charged after its due day (e.g. fees set up on the 18th) gets this much time to pay.
LATE_CHARGE_GRACE = timedelta(days=10)


def this_month() -> date:
    return local_today().replace(day=1)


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
    if rule.basis in (FeeBasis.BY_IDEAL_PARTS, FeeBasis.PER_PERSON):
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


# ЗУЕС чл. 51, ал. 7: an animal that is walked outside pays as one person for electricity, water,
# heating, cleaning and the lift. Of our categories these are the three below.
ANIMAL_CATEGORIES = {FeeCategory.ELECTRICITY, FeeCategory.CLEANING, FeeCategory.ELEVATOR}


def shares_for(db: DbSession, rule: FeeRule, units: list[Unit], month: date) -> list[float] | None:
    """The weight of each unit for a split rule: its ideal parts, or how many people it counts as."""
    if rule.basis == FeeBasis.BY_IDEAL_PARTS:
        return [float(u.ideal_parts or 0) for u in units]
    if rule.basis == FeeBasis.PER_PERSON:
        with_animals = rule.category in ANIMAL_CATEGORIES
        return [headcount(db, u, month)[1 if with_animals else 0] for u in units]
    return None


def custom_amounts(db: DbSession, rule: FeeRule, units: list[Unit]) -> list[int]:
    set_ = dict(
        db.execute(
            select(FeeRuleAmount.unit_id, FeeRuleAmount.amount_cents).where(
                FeeRuleAmount.fee_rule_id == rule.id
            )
        ).all()
    )
    return [set_.get(u.id, 0) for u in units]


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
    totals: dict[uuid.UUID, int] = {}
    today = local_today()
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
                custom_amounts(db, rule, units)
                if rule.basis == FeeBasis.CUSTOM
                else amounts_for(rule, len(units), shares_for(db, rule, units, month)),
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
            totals[unit_id] = totals.get(unit_id, 0) + amount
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
    if totals:
        building_id = notifications.building_of(db, condominium_id)
        for unit_id, total in totals.items():
            notifications.notify(
                db,
                notifications.unit_payer_ids(db, unit_id),
                building_id,
                notifications.Kind.FEE_CHARGED,
                {"unitId": str(unit_id), "amountCents": total, "period": month.isoformat()},
            )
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


def save_rule(
    db: DbSession, user: User, condominium_id: uuid.UUID, data: FeeRuleIn, *, finish: bool = True
) -> FeeRuleOut:
    """Adds a rule or changes one. A change is a new version: the old rule ends where the new one starts.

    `finish=False` (several rules at once) leaves charging the month and the commit to the caller,
    so one rule's charges never make another rule's month look "already charged".
    """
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
                raise _invalid("starts", "Има по-нова версия на тази категория, която вече е начислявана")
            db.delete(old)
        else:
            old.ends = starts

    if data.basis == FeeBasis.BY_IDEAL_PARTS:
        missing = [u.number for u in units_of(db, condominium_id) if not u.ideal_parts]
        if missing:
            shown = ", ".join(missing[:5]) + ("…" if len(missing) > 5 else "")
            raise _invalid("basis", f"Попълни идеалните части на всички обекти. Липсват за ап. {shown}")
    amounts: dict[uuid.UUID, int] = {}
    if data.basis == FeeBasis.CUSTOM:
        units = {u.id for u in units_of(db, condominium_id)}
        amounts = {a.unit_id: a.amount_cents for a in data.unit_amounts or [] if a.unit_id in units}
        if sum(amounts.values()) <= 0:
            raise _invalid("unitAmounts", "Въведи сумата поне за един обект")
    rule = FeeRule(
        condominium_id=condominium_id,
        category=data.category,
        basis=data.basis,
        amount_cents=data.amount_cents,
        due_day=data.due_day,
        starts=starts,
        created_by_id=user.id,
        decision=data.decision,
    )
    if data.basis == FeeBasis.CUSTOM:
        rule.amount_cents = sum(amounts.values())  # the total, for the overview
    db.add(rule)
    db.flush()
    for unit_id, cents in amounts.items():
        db.add(FeeRuleAmount(fee_rule_id=rule.id, unit_id=unit_id, amount_cents=cents))
    db.flush()
    if finish:
        if starts == this_month():
            # A rule for the current month is charged right away, not at the next restart.
            # The new charge is the notice then; a second one about the rules would only repeat it.
            generate_month(db, condominium_id, starts)
        else:
            _tell_rules_changed(db, user, condominium_id, starts)
        db.commit()
    return _rule_out(rule)


# --- „Общо правило“: one way of splitting for many categories at once --------------------------------


def change_basis(db: DbSession, user: User, condominium_id: uuid.UUID, data: BasisChangeIn) -> BasisChangeOut:
    """Shows (apply=False) or makes (apply=True) the same split for the chosen categories.

    The general meeting decides one way of splitting the costs of management and maintenance
    (ЗУЕС чл. 51, ал. 9). Each chosen category gets a new version from its first month not charged
    yet, exactly as a change by hand would. The amount keeps its meaning: 5 € per apartment becomes
    5 € × the apartments as a total, and back. The repair fund always goes by ideal parts (чл. 50,
    ал. 2, т. 1) and a plan set per unit cannot be turned into a formula, so both are refused.
    """
    _require_manager(db, user, condominium_id)
    units = units_of(db, condominium_id)
    if not units:
        raise _invalid("categories", "Няма обекти")
    if data.basis == FeeBasis.BY_IDEAL_PARTS:
        missing = [u.number for u in units if not u.ideal_parts]
        if missing:
            raise _invalid("basis", "Попълни идеалните части на всички обекти")
    changes: list[BasisChangeRowOut] = []
    plans: list[FeeRuleIn] = []
    for category in dict.fromkeys(data.categories):
        if category == FeeCategory.REPAIR_FUND:
            raise _invalid("categories", "Фонд „Ремонт и обновяване“ е винаги по идеални части (ЗУЕС чл. 50)")
        starts = _earliest_change(db, condominium_id, category)
        current = db.scalar(
            select(FeeRule)
            .where(
                FeeRule.condominium_id == condominium_id,
                FeeRule.category == category,
                FeeRule.starts <= starts,
                (FeeRule.ends.is_(None)) | (FeeRule.ends > starts),
            )
            .order_by(FeeRule.starts.desc())
        )
        if current is None:
            raise _invalid("categories", f"Няма такса за категория {category.value}")
        if current.basis == FeeBasis.CUSTOM:
            raise _invalid("categories", "Ръчно зададените суми се сменят поотделно")
        amount = _converted(current.amount_cents, current.basis, data.basis, len(units))
        preview = FeeRule(basis=data.basis, amount_cents=amount, category=category)
        per_unit = amounts_for(preview, len(units), shares_for(db, preview, units, starts))
        changes.append(
            BasisChangeRowOut(
                category=category,
                old_basis=current.basis,
                old_amount_cents=current.amount_cents,
                new_amount_cents=amount,
                starts=starts,
                units=[
                    UnitAmountOut(unit=f"Ап. {u.number} · Вход {u.entrance.name}", amount_cents=cents)
                    for u, cents in zip(units, per_unit, strict=True)
                ],
            )
        )
        plans.append(
            FeeRuleIn(
                category=category,
                basis=data.basis,
                amount_cents=amount,
                due_day=current.due_day,
                starts=starts,
                decision=data.decision,
            )
        )
    if data.apply:
        for plan in plans:
            save_rule(db, user, condominium_id, plan, finish=False)
        if any(plan.starts == this_month() for plan in plans):
            generate_month(db, condominium_id, this_month())
        elif plans:
            _tell_rules_changed(db, user, condominium_id, min(plan.starts for plan in plans))
        db.commit()
    return BasisChangeOut(changes=changes, applied=data.apply)


def _converted(cents: int, old: FeeBasis, new: FeeBasis, unit_count: int) -> int:
    """Per apartment ↔ a total for the building, so nobody's monthly sum jumps by surprise."""
    if old == FeeBasis.PER_UNIT and new != FeeBasis.PER_UNIT:
        return cents * unit_count
    if old != FeeBasis.PER_UNIT and new == FeeBasis.PER_UNIT:
        return max(1, round(cents / unit_count))
    return cents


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
    _tell_rules_changed(db, user, rule.condominium_id, ends)
    db.commit()


def _tell_rules_changed(db: DbSession, user: User, condominium_id: uuid.UUID, starts: date) -> None:
    """Everyone who pays hears that the monthly fees change, and from which month."""
    notifications.notify(
        db,
        notifications.condominium_user_ids(db, condominium_id),
        notifications.building_of(db, condominium_id),
        notifications.Kind.FEE_RULES_CHANGED,
        {"starts": starts.isoformat(), "by": user.full_name},
        skip=user.id,
    )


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
        decision=rule.decision,
        unit_amounts={
            str(a.unit_id): a.amount_cents
            for a in object_session(rule).scalars(  # type: ignore[union-attr]
                select(FeeRuleAmount).where(FeeRuleAmount.fee_rule_id == rule.id)
            )
        }
        if rule.basis == FeeBasis.CUSTOM
        else {},
        counts_animals=rule.basis == FeeBasis.PER_PERSON and rule.category in ANIMAL_CATEGORIES,
    )
