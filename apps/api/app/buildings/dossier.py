"""The dossier of a unit: everything the house book holds about it (ЗУЕС чл. 7, ал. 2 и ал. 6).

Purpose, area and ideal parts are in units.py. Here: the people who live there (with month and year
of birth), the months someone is away, the animals that are walked outside, how the unit is used and
what the owner and the user agreed.

Who sees it: the people of the unit, its manager and the controller (чл. 7, ал. 4). The manager and the
owners change it: an owner's change is their declaration (чл. 7, ал. 3) and goes into the history with
their name, so the manager sees who changed what.

`headcount` is how many people the unit counts as when a fee is split by people (чл. 51):
- lived in: the people who live there, without children under 6 and people away that month; at least 1;
- empty, or used up to 30 days a year: as one person;
- business use (outside visitors, short-term rent): the people times 3 to 5, as the meeting decided;
- each animal adds one person, but only for the five costs of чл. 51, ал. 7 (the fee rule says so).
"""

import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings import access, history
from app.buildings.models import (
    Absence,
    ChangeAction,
    Occupancy,
    OccupancyKind,
    Ownership,
    Person,
    Unit,
    UnitAnimal,
    UnitUsage,
)
from app.buildings.schemas import (
    AbsenceIn,
    AbsenceOut,
    AnimalIn,
    AnimalOut,
    CompanyIn,
    DossierOut,
    DossierPersonOut,
    HouseholdIn,
    PersonBookIn,
    RepresentativeIn,
    UsageIn,
)
from app.db import local_today, utcnow
from app.errors import ApiError, ErrorCode

DEFAULT_BUSINESS_MULTIPLIER = 3.0


def month_start(day: date) -> date:
    return day.replace(day=1)


def under_six(birth_month: date | None, month: date) -> bool:
    if birth_month is None:
        return False  # not entered: counted as an adult, so nobody pays less by leaving it empty
    sixth = birth_month.replace(year=birth_month.year + 6)
    return sixth > month


def _people(db: DbSession, unit_id: uuid.UUID) -> list[tuple[Person, str, Ownership | Occupancy]]:
    owners = db.execute(
        select(Person, Ownership)
        .join(Ownership, Ownership.person_id == Person.id)
        .where(Ownership.unit_id == unit_id, Ownership.ended_at.is_(None))
        .order_by(Ownership.started_at)
    ).all()
    occupants = db.execute(
        select(Person, Occupancy)
        .join(Occupancy, Occupancy.person_id == Person.id)
        .where(Occupancy.unit_id == unit_id, Occupancy.ended_at.is_(None))
        .order_by(Occupancy.started_at)
    ).all()
    # An owner who also lives there is one person, shown once as the owner.
    owner_ids = {p.id for p, _ in owners}
    return [(p, "OWNER", o) for p, o in owners] + [
        (p, o.kind.value, o) for p, o in occupants if p.id not in owner_ids
    ]


def _animals(db: DbSession, unit_id: uuid.UUID) -> list[UnitAnimal]:
    return list(
        db.scalars(
            select(UnitAnimal)
            .where(UnitAnimal.unit_id == unit_id, UnitAnimal.ended_at.is_(None))
            .order_by(UnitAnimal.created_at)
        )
    )


def _absences(db: DbSession, unit_id: uuid.UUID) -> list[Absence]:
    return list(db.scalars(select(Absence).where(Absence.unit_id == unit_id).order_by(Absence.from_month)))


def headcount(db: DbSession, unit: Unit, month: date) -> tuple[float, float]:
    """(people, people with the animals) for a fee split by people in this month."""
    animals = len(_animals(db, unit.id))
    if unit.usage in (UnitUsage.EMPTY, UnitUsage.SHORT_STAY):
        return 1.0, 1.0
    away = {a.person_id for a in _absences(db, unit.id) if a.from_month <= month <= a.to_month}
    counted = sum(
        1
        for person, relation, link in _people(db, unit.id)
        if person.kind != "COMPANY"
        and not (relation == "OWNER" and not link.lives_here)  # type: ignore[union-attr]
        and not under_six(person.birth_month, month)
        and person.id not in away
    )
    people = float(max(counted, 1))
    if unit.usage == UnitUsage.BUSINESS:
        times = float(unit.usage_multiplier or DEFAULT_BUSINESS_MULTIPLIER)
        return people * times, people * times + animals
    return people, people + animals


def dossier(db: DbSession, user: User, unit_id: uuid.UUID) -> DossierOut:
    found = _visible(db, user, unit_id)
    today = month_start(local_today())
    names: dict[uuid.UUID, str] = {}
    people: list[DossierPersonOut] = []
    for person, relation, link in _people(db, unit_id):
        names[person.id] = person.full_name
        people.append(
            DossierPersonOut(
                id=person.id,
                name=person.full_name,
                relation=relation,  # type: ignore[arg-type]
                has_account=person.user_id is not None,
                me=person.user_id == user.id,
                since=link.started_at.date(),
                birth_month=person.birth_month.strftime("%Y-%m") if person.birth_month else None,
                under_six=under_six(person.birth_month, today),
                lives_here=(link.lives_here if relation == "OWNER" else True)  # type: ignore[union-attr]
                and person.kind != "COMPANY",
                kind=person.kind,  # type: ignore[arg-type]
                eik=person.eik,
                email=person.email,
                representative=_representative_name(db, person),
            )
        )
    counted, with_animals = headcount(db, found, today)
    return DossierOut(
        unit_id=found.id,
        usage=found.usage,  # type: ignore[arg-type]
        usage_multiplier=float(found.usage_multiplier) if found.usage_multiplier is not None else None,
        agreements=found.agreements,
        people=people,
        animals=[
            AnimalOut(id=a.id, kind=a.kind, name=a.name, passport=a.passport) for a in _animals(db, unit_id)
        ],  # type: ignore[arg-type]
        absences=[
            AbsenceOut(
                id=a.id,
                person_id=a.person_id,
                person=names.get(a.person_id, a.person.full_name),
                from_month=a.from_month.strftime("%Y-%m"),
                to_month=a.to_month.strftime("%Y-%m"),
            )
            for a in _absences(db, unit_id)
        ],
        counted_people=counted,
        counted_with_animals=with_animals,
        can_edit=_can_edit(db, user, found),
        can_manage=access.is_manager(db, user, found.entrance.condominium_id),
    )


def add_household(db: DbSession, user: User, unit_id: uuid.UUID, data: HouseholdIn) -> DossierOut:
    """A household member or tenant from the declaration. They need no account."""
    found = _editable(db, user, unit_id)
    person = Person(full_name=" ".join(data.full_name.split()), birth_month=data.birth_month)
    db.add(person)
    db.flush()
    db.add(Occupancy(unit_id=found.id, person_id=person.id, kind=OccupancyKind(data.relation)))
    _record(db, user, found, ChangeAction.HOUSEHOLD_ADDED, data.reason)
    db.commit()
    return dossier(db, user, unit_id)


def edit_person(
    db: DbSession, user: User, unit_id: uuid.UUID, person_id: uuid.UUID, data: PersonBookIn
) -> DossierOut:
    found = _editable(db, user, unit_id)
    link = _link(db, unit_id, person_id)
    person = db.get(Person, person_id)
    if person is None:
        raise _not_found()
    if data.birth_month is not None:
        if data.birth_month > local_today():
            raise _invalid("birthMonth", "Датата е в бъдещето")
        person.birth_month = data.birth_month
    if data.lives_here is not None:
        if not isinstance(link, Ownership):
            raise _invalid("livesHere", "Само за собственик")
        link.lives_here = data.lives_here
    _record(db, user, found, ChangeAction.PERSON_CHANGED, data.reason)
    db.commit()
    return dossier(db, user, unit_id)


def remove_household(
    db: DbSession, user: User, unit_id: uuid.UUID, person_id: uuid.UUID, reason: str | None
) -> DossierOut:
    """Moves out (the entry stays in the history). Owners leave only through a change of ownership."""
    found = _editable(db, user, unit_id)
    link = _link(db, unit_id, person_id)
    if isinstance(link, Ownership):
        raise ApiError(400, ErrorCode.VALIDATION_FAILED, "Owners are not removed here")
    link.ended_at = utcnow()
    _record(db, user, found, ChangeAction.HOUSEHOLD_REMOVED, reason)
    db.commit()
    return dossier(db, user, unit_id)


def add_animal(db: DbSession, user: User, unit_id: uuid.UUID, data: AnimalIn) -> DossierOut:
    found = _editable(db, user, unit_id)
    db.add(
        UnitAnimal(
            unit_id=found.id,
            kind=data.kind,
            name=(data.name or "").strip() or None,
            passport=(data.passport or "").strip() or None,
        )
    )
    _record(db, user, found, ChangeAction.ANIMAL_ADDED, data.reason)
    db.commit()
    return dossier(db, user, unit_id)


def remove_animal(
    db: DbSession, user: User, unit_id: uuid.UUID, animal_id: uuid.UUID, reason: str | None
) -> DossierOut:
    found = _editable(db, user, unit_id)
    animal = db.get(UnitAnimal, animal_id)
    if animal is None or animal.unit_id != unit_id or animal.ended_at is not None:
        raise _not_found()
    animal.ended_at = utcnow()
    _record(db, user, found, ChangeAction.ANIMAL_REMOVED, reason)
    db.commit()
    return dossier(db, user, unit_id)


def add_absence(db: DbSession, user: User, unit_id: uuid.UUID, data: AbsenceIn) -> DossierOut:
    found = _editable(db, user, unit_id)
    _link(db, unit_id, data.person_id)
    if data.to_month < data.from_month:
        raise _invalid("toMonth", "Краят е преди началото")
    db.add(
        Absence(
            unit_id=found.id, person_id=data.person_id, from_month=data.from_month, to_month=data.to_month
        )
    )
    _record(db, user, found, ChangeAction.ABSENCE_ADDED, data.reason)
    db.commit()
    return dossier(db, user, unit_id)


def remove_absence(
    db: DbSession, user: User, unit_id: uuid.UUID, absence_id: uuid.UUID, reason: str | None
) -> DossierOut:
    found = _editable(db, user, unit_id)
    absence = db.get(Absence, absence_id)
    if absence is None or absence.unit_id != unit_id:
        raise _not_found()
    db.delete(absence)
    _record(db, user, found, ChangeAction.ABSENCE_REMOVED, reason)
    db.commit()
    return dossier(db, user, unit_id)


def set_usage(db: DbSession, user: User, unit_id: uuid.UUID, data: UsageIn) -> DossierOut:
    found = _editable(db, user, unit_id)
    found.usage = data.usage
    found.usage_multiplier = (
        None
        if data.usage != UnitUsage.BUSINESS
        else (data.usage_multiplier if data.usage_multiplier is not None else DEFAULT_BUSINESS_MULTIPLIER)
    )
    found.agreements = (data.agreements or "").strip() or None
    _record(db, user, found, ChangeAction.UNIT_USAGE_CHANGED, data.reason)
    db.commit()
    return dossier(db, user, unit_id)


def add_company(db: DbSession, user: User, unit_id: uuid.UUID, data: CompanyIn) -> DossierOut:
    """A company as an owner. Only the manager: owners are checked against the house book."""
    found = _manager_only(db, user, unit_id)
    company = Person(
        full_name=" ".join(data.name.split()),
        kind="COMPANY",
        eik=data.eik,
        email=data.email,
        representative_id=_representative_id(db, data.representative_email),
    )
    db.add(company)
    db.flush()
    db.add(Ownership(unit_id=found.id, person_id=company.id, lives_here=False))
    _record(db, user, found, ChangeAction.COMPANY_OWNER_ADDED, data.reason)
    db.commit()
    return dossier(db, user, unit_id)


def set_representative(
    db: DbSession, user: User, unit_id: uuid.UUID, person_id: uuid.UUID, data: RepresentativeIn
) -> DossierOut:
    found = _manager_only(db, user, unit_id)
    _link(db, unit_id, person_id)
    company = db.get(Person, person_id)
    if company is None or company.kind != "COMPANY":
        raise _not_found()
    company.representative_id = _representative_id(db, data.email)
    _record(db, user, found, ChangeAction.REPRESENTATIVE_CHANGED, data.reason)
    db.commit()
    return dossier(db, user, unit_id)


# --- helpers ---------------------------------------------------------------------------------------


def _visible(db: DbSession, user: User, unit_id: uuid.UUID) -> Unit:
    found = db.get(Unit, unit_id)
    if found is None:
        raise _not_found()
    condominium_id = found.entrance.condominium_id
    if not (
        access.owns_unit(db, user, unit_id)
        or access.lives_in(db, user, unit_id)
        or access.is_manager(db, user, condominium_id)
        or access.is_controller(db, user, condominium_id)
    ):
        raise _not_found()
    return found


def _can_edit(db: DbSession, user: User, unit: Unit) -> bool:
    return access.is_manager(db, user, unit.entrance.condominium_id) or access.owns_unit(db, user, unit.id)


def _editable(db: DbSession, user: User, unit_id: uuid.UUID) -> Unit:
    found = _visible(db, user, unit_id)
    if not _can_edit(db, user, found):
        raise ApiError(403, ErrorCode.FORBIDDEN, "Only the manager or an owner")
    return found


def _manager_only(db: DbSession, user: User, unit_id: uuid.UUID) -> Unit:
    found = _visible(db, user, unit_id)
    if not access.is_manager(db, user, found.entrance.condominium_id):
        raise ApiError(403, ErrorCode.FORBIDDEN, "Only the manager")
    return found


def _representative_id(db: DbSession, email: str | None) -> uuid.UUID | None:
    """The person record of the account with this e-mail. It must already be registered."""
    if email is None:
        return None
    account = db.scalar(select(User).where(User.email == email))
    if account is None:
        raise _invalid("representativeEmail", "Няма профил с този имейл")
    return access.person_for(db, account).id


def _representative_name(db: DbSession, person: Person) -> str | None:
    if person.representative_id is None:
        return None
    representative = db.get(Person, person.representative_id)
    return representative.full_name if representative else None


def _link(db: DbSession, unit_id: uuid.UUID, person_id: uuid.UUID) -> Ownership | Occupancy:
    for table in (Ownership, Occupancy):
        link = db.scalar(
            select(table).where(
                table.unit_id == unit_id, table.person_id == person_id, table.ended_at.is_(None)
            )
        )
        if link is not None:
            return link
    raise _not_found()


def _record(db: DbSession, user: User, unit: Unit, action: ChangeAction, reason: str | None) -> None:
    history.record(db, unit.entrance.building_id, user, action, history.unit_subject(unit), reason)


def _invalid(field: str, message: str) -> ApiError:
    return ApiError(400, ErrorCode.VALIDATION_FAILED, "Invalid", {field: message})


def _not_found() -> ApiError:
    return ApiError(404, ErrorCode.NOT_FOUND, "Not found")
