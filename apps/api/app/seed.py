"""Demo data: two fictional buildings and a test account for every role.

The regulation asks for test accounts for all main roles, so the jury can try the system.
All names and addresses are invented. Running it again changes nothing.

    uv run python -m app.seed

Test accounts (password for all: DEMO_PASSWORD below):
    upravitel@example.com    manager of „Липите“ entrance Б and of „Изгрев“, owner of ап. 7 in entrance А
    upravitel.a@example.com  manager of „Липите“ entrance А
    sobstvenik@example.com   owner of ап. 12 in „Липите“ А and of ап. 3 in „Изгрев“; „Изгрев“ cash controller
    naematel@example.com     tenant in ап. 3 in „Изгрев“; waiting for approval for ап. 5 in „Липите“ А
    bez.sgrada@example.com   registered, no building yet
"""

import base64
import uuid
from datetime import date, timedelta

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
from app.finance.charges import generate_month, this_month, units_of
from app.finance.models import (
    Charge,
    FeeBasis,
    FeeCategory,
    FeeRule,
    Payment,
    PaymentAllocation,
    PaymentStatus,
)
from app.finance.payments import settle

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


DEMO_FEES = (
    (FeeCategory.CLEANING, 500),
    (FeeCategory.ELECTRICITY, 500),
    (FeeCategory.ELEVATOR, 800),
    (FeeCategory.MANAGEMENT, 1200),
    (FeeCategory.REPAIR_FUND, 1500),
)


def seed_finance(db: DbSession) -> bool:
    """Fees from last month for the demo buildings, with some apartments already paid.

    Separate from `seed`, so databases created before the finance module get it too.
    """
    izgrev = db.scalar(select(Condominium).where(Condominium.join_code == "IZGREV55"))
    lipite_b = db.scalar(select(Condominium).where(Condominium.join_code == "LIPITEB7"))
    if izgrev is None or db.scalar(select(FeeRule.id).where(FeeRule.condominium_id == izgrev.id)):
        return False
    last_month = (this_month() - timedelta(days=1)).replace(day=1)
    for condominium in (izgrev, lipite_b):
        if condominium is None:
            continue
        for category, cents in DEMO_FEES:
            db.add(
                FeeRule(
                    condominium_id=condominium.id,
                    category=category,
                    basis=FeeBasis.PER_UNIT,
                    amount_cents=cents,
                    due_day=10,
                    starts=last_month,
                )
            )
        db.flush()
        for month in (last_month, this_month()):
            generate_month(db, condominium.id, month)
        db.flush()
        # Most apartments paid last month; the first two still owe it (they show as "не са платили").
        for unit in units_of(db, condominium.id)[2:]:
            _demo_payment(db, unit.id, last_month)
    db.commit()
    return True


def _demo_payment(db: DbSession, unit_id: uuid.UUID, month: date) -> None:
    """A finished card payment, as if made through the app (the journal gets it too)."""
    charges = db.scalars(select(Charge).where(Charge.unit_id == unit_id, Charge.period == month)).all()
    payment = Payment(
        unit_id=unit_id,
        amount_cents=sum(c.amount_cents for c in charges),
        status=PaymentStatus.CREATED,
        provider="seed",
        provider_ref=f"seed_{unit_id}_{month:%Y%m}",
    )
    db.add(payment)
    db.flush()
    for charge in charges:
        db.add(
            PaymentAllocation(payment_id=payment.id, charge_id=charge.id, amount_cents=charge.amount_cents)
        )
    db.flush()
    settle(db, payment.provider_ref, "paid")


# A tiny but valid PDF, so the demo invoice opens in any viewer.
DEMO_INVOICE = (
    b"%PDF-1.4 1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj 2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj "
    b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 200]>>endobj trailer<</Root 1 0 R>> %%EOF"
)


def seed_cash(db: DbSession) -> bool:
    """The cash book of „Изгрев“: a receipt, an invoice, a craftsman without one, and a controller."""
    from app.cash import service as cash
    from app.cash.models import CashReceipt
    from app.cash.schemas import ControllerIn, DocumentIn, ExpenseIn, IncomeIn

    izgrev = db.scalar(select(Condominium).where(Condominium.join_code == "IZGREV55"))
    maria = db.scalar(select(User).where(User.email == "upravitel@example.com"))
    if (
        izgrev is None
        or maria is None
        or db.scalar(select(CashReceipt.id).where(CashReceipt.condominium_id == izgrev.id))
    ):
        return False
    # Калоян (ап. 1, no account) pays last month in cash.
    unit = find_unit(db, izgrev, "А", "1")
    owed = [
        c.id for c in db.scalars(select(Charge).where(Charge.unit_id == unit.id)) if c.period < this_month()
    ]
    if owed:
        cash.record_income(db, maria, izgrev.id, IncomeIn(unit_id=unit.id, charge_ids=owed))
    invoice = cash.upload_document(
        db,
        maria,
        izgrev.id,
        DocumentIn(
            filename="Фактура_0000004182.pdf",
            content_type="application/pdf",
            data=base64.b64encode(DEMO_INVOICE).decode(),
        ),
    )
    today = utcnow().date()
    cash.record_expense(
        db,
        maria,
        izgrev.id,
        ExpenseIn(
            amount_cents=2400,
            spent_on=today,
            category=FeeCategory.MAINTENANCE,
            supplier="Електро Сервиз ЕООД",
            eik="204581337",
            document_no="0000004182",
            document_id=invoice.id,
            description="Крушки за стълбището",
        ),
    )
    cash.record_expense(
        db,
        maria,
        izgrev.id,
        ExpenseIn(
            amount_cents=3500,
            spent_on=today,
            category=FeeCategory.MAINTENANCE,
            supplier="Георги Колев · ел. техник",
            description="Смяна на ключ в мазето",
            no_document=True,
            no_document_reason="Майстор без бележка",
            craftsman_phone="0888123456",
        ),
    )
    # Георги (owner of ап. 3) checks expenses without a document.
    georgi = db.scalar(
        select(Person).join(User, User.id == Person.user_id).where(User.email == "sobstvenik@example.com")
    )
    if georgi is not None:
        cash.set_controller(db, maria, izgrev.id, ControllerIn(person_id=georgi.id))
    return True


def main() -> None:
    with get_session_factory()() as db:
        created = seed(db)
        fees = seed_finance(db)
        cash = seed_cash(db)
    print("Demo data created." if created else "Demo data already present; nothing changed.")
    if fees:
        print("Demo fees created.")
    if cash:
        print("Demo cash book created.")


if __name__ == "__main__":
    main()
