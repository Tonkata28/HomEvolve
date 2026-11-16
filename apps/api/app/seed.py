"""Demo data: two fictional buildings and a test account for every role.

The regulation asks for test accounts for all main roles, so the jury can try the system.
All names and addresses are invented. Running it again changes nothing.

    uv run python -m app.seed

Test accounts (password for all: DEMO_PASSWORD below):
    upravitel@example.com    manager of „Липите“ entrance Б and of „Изгрев“, owner of ап. 7 in entrance А
    upravitel.a@example.com  manager of „Липите“ entrance А
    sobstvenik@example.com   owner of ап. 12 in „Липите“ А and of ап. 3 in „Изгрев“
    naematel@example.com     tenant in ап. 3 in „Изгрев“; waiting for approval for ап. 5 in „Липите“ А
    bez.sgrada@example.com   registered, no building yet
"""

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.auth.passwords import hash_password
from app.buildings.access import person_for
from app.buildings.models import (
    BankAccount,
    Condominium,
    JoinRequest,
    JoinRole,
    ManagementMode,
    Occupancy,
    OccupancyKind,
    Ownership,
    Person,
    RequestStatus,
    Unit,
)
from app.buildings.setup import create_structure, find_unit, make_manager
from app.db import get_session_factory, utcnow

DEMO_PASSWORD = "HomEvolve-Demo-2026"  # noqa: S105  (public demo accounts, synthetic data only)


def three_per_floor(count: int) -> list[tuple[str, int]]:
    """Apartment numbers 1..count, three on each floor starting from the first."""
    return [(str(n), (n - 1) // 3 + 1) for n in range(1, count + 1)]


def create_building(db: DbSession, **kwargs) -> dict[str, Condominium]:
    return create_structure(db, **kwargs)


def make_owner(db: DbSession, user: User, unit: Unit) -> None:
    db.add(Ownership(unit_id=unit.id, person_id=person_for(db, user).id))
    db.flush()


def make_tenant(db: DbSession, user: User, unit: Unit) -> None:
    db.add(Occupancy(unit_id=unit.id, person_id=person_for(db, user).id, kind=OccupancyKind.TENANT))
    db.flush()


def demo_user(db: DbSession, email: str, full_name: str) -> User:
    user = User(
        email=email,
        full_name=full_name,
        password_hash=hash_password(DEMO_PASSWORD),
        email_verified_at=utcnow(),
        terms_accepted_at=utcnow(),
    )
    db.add(user)
    db.flush()
    return user


def seed(db: DbSession) -> bool:
    """Creates the demo data once. Returns False if it was already there."""
    if db.scalar(select(User.id).where(User.email == "upravitel@example.com")):
        return False

    maria = demo_user(db, "upravitel@example.com", "Мария Петрова")
    ivan = demo_user(db, "upravitel.a@example.com", "Иван Димитров")
    georgi = demo_user(db, "sobstvenik@example.com", "Георги Иванов")
    elena = demo_user(db, "naematel@example.com", "Елена Стоянова")
    demo_user(db, "bez.sgrada@example.com", "Петър Николов")

    lipite = create_building(
        db,
        name="Сграда „Липите“",
        address="ул. Липа 12",
        city="София",
        mode=ManagementMode.SEPARATE,
        entrances={"А": three_per_floor(12), "Б": three_per_floor(12)},
        codes={"А": "LIPITEA7", "Б": "LIPITEB7"},
    )
    izgrev = create_building(
        db,
        name="Блок „Изгрев“",
        address="ул. Изгрев 5",
        city="Пловдив",
        mode=ManagementMode.TOGETHER,
        entrances={"А": three_per_floor(9)},
        codes={"*": "IZGREV55"},
    )

    make_manager(db, maria, lipite["Б"])
    make_manager(db, ivan, lipite["А"])
    make_manager(db, maria, izgrev["А"])
    make_owner(db, maria, find_unit(db, lipite["А"], "А", "7"))
    make_owner(db, georgi, find_unit(db, lipite["А"], "А", "12"))
    make_owner(db, georgi, find_unit(db, izgrev["А"], "А", "3"))
    make_tenant(db, elena, find_unit(db, izgrev["А"], "А", "3"))
    # Bank accounts and owners from the house book who never registered ("непотвърдени").
    for condominium, holder in ((lipite["Б"], "ЕС ул. Липа 12, вх. Б"), (izgrev["А"], "ЕС ул. Изгрев 5")):
        db.add(
            BankAccount(
                condominium_id=condominium.id, holder=holder, iban="BG80BNBG96611020345678", bank_name="ОББ"
            )
        )
    for condominium, entrance, number, name in (
        (lipite["Б"], "Б", "1", "Здравко Айвазов"),
        (lipite["Б"], "Б", "2", "Антонио Симеонов"),
        (izgrev["А"], "А", "1", "Калоян Киков"),
    ):
        person = Person(full_name=name)
        db.add(person)
        db.flush()
        db.add(Ownership(unit_id=find_unit(db, condominium, entrance, number).id, person_id=person.id))

    db.add(
        JoinRequest(
            user_id=elena.id,
            condominium_id=lipite["А"].id,
            unit_id=find_unit(db, lipite["А"], "А", "5").id,
            role=JoinRole.TENANT,
            status=RequestStatus.PENDING,
        )
    )
    db.commit()
    return True


def main() -> None:
    with get_session_factory()() as db:
        created = seed(db)
    print("Demo data created." if created else "Demo data already present; nothing changed.")


if __name__ == "__main__":
    main()
