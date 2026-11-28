"""Quorum and majorities by ideal parts (ЗУЕС чл. 15 и чл. 17).

The manager ticks which units were represented (in person, by proxy, online) and how each voted.
Everything here is a plain sum of the units' ideal parts; the protocol shows the result and the law
it follows. The manager still records the outcome: the app explains, it does not overrule.

Quorum (чл. 15):
- at the announced hour: at least 51 % of the ideal parts, or 75 % when one person or company owns
  more than 51 % (ал. 4);
- an hour later: at least 26 % (ал. 2);
- the next day: whatever is represented (ал. 3).

Majority (чл. 17): of all ideal parts for the decisions the law lists (100 %, 75 %, 51 %, over 50 %),
otherwise over 50 % of the ideal parts represented (ал. 3).
"""

import uuid
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.buildings.models import Entrance, Ownership, Unit

FIRST_QUORUM = 51.0
DOMINANT_OWNER_QUORUM = 75.0
AFTER_HOUR_QUORUM = 26.0

# (share of what is needed, compared to all ideal parts or only the represented ones, strictly more?)
MAJORITIES: dict[str, tuple[float, str, bool]] = {
    "ALL_100": (100.0, "all", False),  # чл. 17, ал. 2, т. 1: building on, rights to build
    "MIN_75": (75.0, "all", False),  # т. 2-4: useful costs, loans, forgiving debts
    "MIN_51": (51.0, "all", False),  # т. 5, 8: major renovation, how fees are split
    "OVER_50_ALL": (50.0, "all", True),  # т. 6-7: equipment on the building, choosing the manager
    "OVER_50_PRESENT": (50.0, "present", True),  # ал. 3: everything else
}


@dataclass
class Quorum:
    represented: float  # % of the ideal parts present
    needed: float
    reached: bool
    dominant_owner: bool


@dataclass
class Tally:
    for_: float
    against: float
    abstain: float
    base: float  # what the majority is measured against (all or represented)
    needed: float
    passes: bool


def shares(db: DbSession, condominium_id: uuid.UUID) -> dict[str, float]:
    units = db.scalars(
        select(Unit)
        .join(Entrance, Entrance.id == Unit.entrance_id)
        .where(Entrance.condominium_id == condominium_id)
    )
    return {str(u.id): float(u.ideal_parts or 0) for u in units}


def dominant_owner(db: DbSession, condominium_id: uuid.UUID) -> bool:
    """One person or company owns more than 51 % of the ideal parts (чл. 15, ал. 4)."""
    owned: dict[uuid.UUID, Decimal] = {}
    for person_id, parts in db.execute(
        select(Ownership.person_id, Unit.ideal_parts)
        .join(Unit, Unit.id == Ownership.unit_id)
        .join(Entrance, Entrance.id == Unit.entrance_id)
        .where(Entrance.condominium_id == condominium_id, Ownership.ended_at.is_(None))
    ):
        owned[person_id] = owned.get(person_id, Decimal(0)) + (parts or Decimal(0))
    return any(total > 51 for total in owned.values())


def quorum(unit_shares: dict[str, float], present: list[str], round_: str, dominant: bool) -> Quorum:
    represented = round(sum(unit_shares.get(u, 0.0) for u in set(present)), 3)
    if round_ == "NEXT_DAY":
        needed = 0.0
    elif round_ == "AFTER_HOUR":
        needed = AFTER_HOUR_QUORUM
    else:
        needed = DOMINANT_OWNER_QUORUM if dominant else FIRST_QUORUM
    return Quorum(
        represented=represented, needed=needed, reached=represented >= needed, dominant_owner=dominant
    )


def tally(unit_shares: dict[str, float], present: list[str], votes: dict[str, str], majority: str) -> Tally:
    def total(choice: str) -> float:
        return round(
            sum(unit_shares.get(u, 0.0) for u, v in votes.items() if v == choice and u in present), 3
        )

    needed, against_what, strictly = MAJORITIES.get(majority, MAJORITIES["OVER_50_PRESENT"])
    everything = sum(unit_shares.values())
    base = everything if against_what == "all" else sum(unit_shares.get(u, 0.0) for u in set(present))
    for_ = total("FOR")
    share = for_ / base * 100 if base > 0 else 0.0
    passes = share > needed if strictly else share >= needed - 1e-9
    return Tally(
        for_=for_,
        against=total("AGAINST"),
        abstain=total("ABSTAIN"),
        base=round(base, 3),
        needed=needed,
        passes=passes,
    )
