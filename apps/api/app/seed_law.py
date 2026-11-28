"""Demo data that follows ЗУЕС, and the parts of „Липите“ вход А that were still empty.

Run with the rest of the demo data (`pnpm db:seed`, or `python -m app.seed` on Heroku). Every
part checks on its own whether it is already there, so a second run changes nothing, and a
database seeded before this file existed gets exactly the missing parts.

- Fees split the way the law says when the meeting has not decided otherwise: management,
  cleaning, electricity and the lift by the people who live in each unit (ЗУЕС чл. 51, ал. 1),
  the repair fund by ideal parts (чл. 50, ал. 2). In „Изгрев“ and „Липите“ Б this is a change
  decided by the general meeting, so it starts from the first month not charged yet; „Липите“ А
  has it from its first fee.
- The households in the dossiers that make the split visible: a child under 6 who does not pay
  (чл. 51, ал. 2), a dog that counts for the lift (чл. 51, ал. 3), an owner who lets the flat.
- „Поддръжка и контакти“ for both buildings (the building chat sends people there).
- A poll and an upcoming meeting in „Липите“ А, announced at least 7 days ahead (чл. 13, ал. 1).

Everything goes through the same services the app uses, so the history of changes, the
notifications and the rights are exactly what a real manager would produce.
"""

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings.models import Condominium, Person, SupportCategory, SupportContact, Unit
from app.buildings.setup import find_unit
from app.db import utcnow
from app.finance.models import FeeBasis, FeeCategory, FeeRule

# The four costs of management and maintenance that the law splits by people (чл. 51, ал. 1).
BY_PEOPLE = [FeeCategory.CLEANING, FeeCategory.ELECTRICITY, FeeCategory.ELEVATOR, FeeCategory.MANAGEMENT]
LAW_DECISION = "Решение на ОС от 19.10.2026, т. 2"

# Fictional companies with numbers from no real exchange, so nobody real gets called by the demo.
CONTACTS = [
    (SupportCategory.LIFT, "Асансьор Сервиз ЕООД", "Дежурен техник 24/7", "+359700100101"),
    (SupportCategory.DOORS, "Домофон Експрес ООД", "Домофони, брави и входната врата", "+359700100202"),
    (SupportCategory.EMERGENCY, "Аварийна служба ВиК", "Спукана тръба, наводнение", "+359700100303"),
]


def seed_law(db: DbSession) -> list[str]:
    """Returns what was added this time (empty when everything was already there)."""
    from app.seed import _demo_payment

    users = {u.email: u for u in db.scalars(select(User))}
    maria = users.get("upravitel@example.com")
    ivan = users.get("upravitel.a@example.com")
    georgi = users.get("sobstvenik@example.com")
    codes = {c.join_code: c for c in db.scalars(select(Condominium))}
    izgrev, lipite_a, lipite_b = codes.get("IZGREV55"), codes.get("LIPITEA7"), codes.get("LIPITEB7")
    if not (maria and ivan and georgi and izgrev and lipite_a and lipite_b):
        return []
    done: list[str] = []

    if _households(db, georgi, maria, izgrev, lipite_a):
        done.append("households")
    if _contacts(db, maria, izgrev) | _contacts(db, ivan, lipite_a):
        done.append("support contacts")
    if _fees_lipite_a(db, lipite_a, _demo_payment):
        done.append("fees of Липите А")
    for manager, condominium in ((maria, izgrev), (maria, lipite_b)):
        if _law_split(db, manager, condominium):
            done.append(f"split by law in {condominium.join_code}")
    if _community_lipite_a(db, ivan, maria, lipite_a):
        done.append("poll and meeting in Липите А")
    return done


def _unit(db: DbSession, condominium: Condominium, number: str) -> Unit:
    entrance = "Б" if condominium.join_code == "LIPITEB7" else "А"
    return find_unit(db, condominium, entrance, number)


def _households(db: DbSession, georgi: User, maria: User, izgrev: Condominium, lipite_a: Condominium) -> bool:
    """Георги lives in „Липите“ 12 with his wife and a small child, and lets „Изгрев“ 3 to Елена."""
    from app.buildings import dossier
    from app.buildings.schemas import AnimalIn, HouseholdIn, PersonBookIn

    me = db.scalar(select(Person).where(Person.user_id == georgi.id))
    if me is None or me.birth_month is not None:
        return False
    home = _unit(db, lipite_a, "12")
    reason = "Декларация по чл. 7, ал. 3 ЗУЕС"
    dossier.edit_person(
        db, georgi, home.id, me.id, PersonBookIn(birth_month="1984-03", lives_here=True, reason=reason)
    )
    dossier.add_household(
        db, georgi, home.id, HouseholdIn(full_name="Мила Иванова", birth_month="1987-09", reason=reason)
    )
    # Under 6: listed in the book, but not counted for the fees (чл. 51, ал. 2).
    dossier.add_household(
        db, georgi, home.id, HouseholdIn(full_name="Ния Иванова", birth_month="2023-05", reason=reason)
    )
    dossier.add_animal(db, georgi, home.id, AnimalIn(kind="DOG", name="Рекс", reason=reason))

    # „Изгрев“ 3 is let to Елена: Георги owns it but does not live there, so only she is counted.
    let = _unit(db, izgrev, "3")
    dossier.edit_person(db, maria, let.id, me.id, PersonBookIn(lives_here=False, reason=reason))
    return True


def _contacts(db: DbSession, manager: User, condominium: Condominium) -> bool:
    from app.buildings import registers
    from app.buildings.schemas import SupportContactIn

    building_id = condominium.building_id
    if db.scalar(select(SupportContact.id).where(SupportContact.building_id == building_id)):
        return False
    for category, name, note, phone in CONTACTS:
        registers.add_support_contact(
            db,
            manager,
            building_id,
            SupportContactIn(
                category=category, name=name, note=note, phone=phone, reason="Договор за поддръжка"
            ),
        )
    return True


def _fees_lipite_a(db: DbSession, lipite_a: Condominium, pay) -> bool:
    """Fees from last month, split by law from the start; most units paid last month."""
    from app.finance.charges import generate_month, this_month, units_of

    if db.scalar(select(FeeRule.id).where(FeeRule.condominium_id == lipite_a.id)):
        return False
    units = units_of(db, lipite_a.id)
    last_month = (this_month() - timedelta(days=1)).replace(day=1)
    # Totals for the entrance: the same money as 5/5/8/12/15 € per flat, shared out by the law.
    per_flat = {
        FeeCategory.CLEANING: 500,
        FeeCategory.ELECTRICITY: 500,
        FeeCategory.ELEVATOR: 800,
        FeeCategory.MANAGEMENT: 1200,
        FeeCategory.REPAIR_FUND: 1500,
    }
    for category, cents in per_flat.items():
        basis = FeeBasis.BY_IDEAL_PARTS if category == FeeCategory.REPAIR_FUND else FeeBasis.PER_PERSON
        db.add(
            FeeRule(
                condominium_id=lipite_a.id,
                category=category,
                basis=basis,
                amount_cents=cents * len(units),
                due_day=10,
                starts=last_month,
                decision="Решение на ОС от 15.09.2026, т. 2",
            )
        )
    db.flush()
    for month in (last_month, this_month()):
        generate_month(db, lipite_a.id, month)
    db.flush()
    for unit in units[2:]:  # the first two still owe last month
        pay(db, unit.id, last_month)
    db.commit()
    return True


def _law_split(db: DbSession, manager: User, condominium: Condominium) -> bool:
    """A decision of the general meeting changes the split from the first month not charged yet."""
    from app.finance.charges import _earliest_change, change_basis, save_rule, units_of
    from app.finance.schemas import BasisChangeIn, FeeRuleIn

    current = db.scalars(
        select(FeeRule).where(
            FeeRule.condominium_id == condominium.id,
            FeeRule.category == FeeCategory.ELEVATOR,
            FeeRule.ends.is_(None),
        )
    ).first()
    if current is None or current.basis != FeeBasis.PER_UNIT:
        return False
    change_basis(
        db,
        manager,
        condominium.id,
        BasisChangeIn(basis="PER_PERSON", categories=BY_PEOPLE, decision=LAW_DECISION, apply=True),
    )
    fund = db.scalars(
        select(FeeRule).where(
            FeeRule.condominium_id == condominium.id,
            FeeRule.category == FeeCategory.REPAIR_FUND,
            FeeRule.ends.is_(None),
        )
    ).first()
    if fund is not None and fund.basis == FeeBasis.PER_UNIT:
        save_rule(
            db,
            manager,
            condominium.id,
            FeeRuleIn(
                category=FeeCategory.REPAIR_FUND,
                basis=FeeBasis.BY_IDEAL_PARTS,
                amount_cents=fund.amount_cents * len(units_of(db, condominium.id)),
                due_day=fund.due_day,
                starts=_earliest_change(db, condominium.id, FeeCategory.REPAIR_FUND),
                decision=LAW_DECISION,
            ),
        )
    return True


POLL = "Да сменим ли осветлението на стълбището с LED лампи с датчик?"


def _community_lipite_a(db: DbSession, ivan: User, maria: User, lipite_a: Condominium) -> bool:
    from app.community import service as community
    from app.community.models import Poll
    from app.community.schemas import PollIn
    from app.meetings.models import AgendaItem, Meeting, MeetingFormat, MeetingKind

    if db.scalar(select(Poll.id).where(Poll.question == POLL)):
        return False
    poll = community.create_poll(
        db,
        ivan,
        lipite_a.building_id,
        PollIn(condominium_id=lipite_a.id, question=POLL, options=["Да", "Не", "Само на партера"], days=7),
    )
    # Only owners vote (Иван manages the entrance but owns nothing in it). Мария owns ап. 7, so she
    # has voted; Георги has not, so his home screen asks him to.
    community.vote(db, maria, poll.id, poll.options[0].id)

    # An upcoming general meeting, announced 12 days ahead (the law asks for at least 7).
    starts = (utcnow() + timedelta(days=12)).replace(hour=16, minute=30, second=0, microsecond=0)
    meeting = Meeting(
        condominium_id=lipite_a.id,
        building_id=lipite_a.building_id,
        kind=MeetingKind.GENERAL,
        starts_at=starts,
        place="Фоайе, вход А",
        format=MeetingFormat.IN_PERSON,
        chair=ivan.full_name,
        created_by_id=ivan.id,
        created_by_name=ivan.full_name,
    )
    db.add(meeting)
    db.flush()
    agenda = ["Годишен отчет на касата", "Бюджет за 2027 г.", "Осветление на стълбището"]
    db.add_all(AgendaItem(meeting_id=meeting.id, position=i, title=t) for i, t in enumerate(agenda))
    db.commit()
    return True
