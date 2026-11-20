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

from app.access.models import AccessDevice
from app.auth.models import User
from app.auth.passwords import hash_password
from app.buildings.access import person_for
from app.buildings.models import (
    BankAccount,
    Building,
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
    _cover_cash(db, maria, izgrev, 5900)  # enough for the two expenses below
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


def _cover_cash(db: DbSession, manager: User, condominium: Condominium, needed_cents: int) -> bool:
    """Takes last months' fees in cash from apartments whose owners have no account, until the cash
    box holds `needed_cents`. Returns True if anything was recorded. Safe to run again."""
    from app.buildings.access import unit_has_registered_owner
    from app.cash import service as cash
    from app.cash.schemas import IncomeIn
    from app.finance.payments import paid_by_charge

    recorded = False
    for unit in units_of(db, condominium.id):
        if cash.cash_balance(db, condominium.id) >= needed_cents:
            break
        if unit_has_registered_owner(db, unit.id):
            continue  # registered owners pay for themselves in the demo
        charges = [
            c for c in db.scalars(select(Charge).where(Charge.unit_id == unit.id)) if c.period < this_month()
        ]
        paid = paid_by_charge(db, [c.id for c in charges])
        owed = [c.id for c in charges if c.amount_cents > paid.get(c.id, 0)]
        if owed:
            cash.record_income(db, manager, condominium.id, IncomeIn(unit_id=unit.id, charge_ids=owed))
            recorded = True
    return recorded


def seed_cash_balance(db: DbSession) -> bool:
    """An older demo database could hold more cash expenses than income (the cash book of „Изгрев“
    was below zero). Brings it back above zero; does nothing when it already is."""
    izgrev = db.scalar(select(Condominium).where(Condominium.join_code == "IZGREV55"))
    maria = db.scalar(select(User).where(User.email == "upravitel@example.com"))
    if izgrev is None or maria is None:
        return False
    from app.cash import service as cash

    if cash.cash_balance(db, izgrev.id) >= 0:
        return False
    return _cover_cash(db, maria, izgrev, 0)


def seed_community(db: DbSession) -> bool:
    """„Изгрев“ comes alive: chat, signals, a poll, a past meeting with a protocol, and the next one."""
    from app.chat import service as chat
    from app.chat.schemas import MessageIn
    from app.community import service as community
    from app.community.models import Issue
    from app.community.schemas import IssueIn, PollIn, StatusIn
    from app.meetings.models import AgendaItem, Meeting, MeetingFormat, MeetingKind, Protocol, ProtocolStatus

    izgrev = db.scalar(select(Condominium).where(Condominium.join_code == "IZGREV55"))
    users = {u.email: u for u in db.scalars(select(User))}
    maria, georgi, elena = (
        users.get("upravitel@example.com"),
        users.get("sobstvenik@example.com"),
        users.get("naematel@example.com"),
    )
    if izgrev is None or not (maria and georgi and elena):
        return False
    building = izgrev.building_id
    if db.scalar(select(Issue.id).where(Issue.building_id == building)):
        return False

    def say(user: User, conversation_id, text: str) -> None:
        chat.send(db, user, conversation_id, MessageIn(client_id=uuid.uuid4(), text=text))

    general = chat.conversations(db, maria, building)[0].id
    chat.announce(
        db, maria, building, "Добре дошли в общия чат на „Изгрев“! Тук пишем за общите неща на блока."
    )
    say(georgi, general, "Здравейте! Някой знае ли кога ще оправят осветлението на втория етаж?")
    say(elena, general, "И при нас е тъмно вечер. Подадох и сигнал.")
    say(maria, general, "Електротехникът идва в четвъртък. Ще пиша, щом е готово.")
    chat.send_direct(
        db,
        georgi,
        building,
        maria.id,
        MessageIn(client_id=uuid.uuid4(), text="Здравей! Ще донеса офертите за покрива в събота."),
    )

    light = community.report(
        db,
        georgi,
        building,
        IssueIn(
            title="Осветление в коридора",
            description="Осветлението на втория етаж не работи от вчера.",
            entrance="А",
            floor=2,
        ),
    )
    community.confirm(db, elena, light.id, True)
    community.set_status(
        db, maria, light.id, StatusIn(status="IN_PROGRESS", note="Очаква се посещение от електротехник.")
    )
    community.report(
        db,
        elena,
        building,
        IssueIn(
            title="Вратата не се затваря",
            description="Входната врата остава отворена, бравата заяжда.",
            entrance="А",
        ),
    )

    poll = community.create_poll(
        db,
        maria,
        building,
        PollIn(question="Да бъде ли обновено осветлението във входа?", options=["Да", "Не"], days=3),
    )
    community.vote(db, georgi, poll.id, poll.options[0].id)

    # A past general meeting with a published protocol, written straight into the tables
    # (the app itself does not allow planning a meeting in the past).
    past = Meeting(
        condominium_id=izgrev.id,
        building_id=building,
        kind=MeetingKind.GENERAL,
        starts_at=utcnow() - timedelta(days=31),
        place="Фоайе, вход А",
        format=MeetingFormat.IN_PERSON,
        chair=maria.full_name,
        secretary=georgi.full_name,
        created_by_id=maria.id,
        created_by_name=maria.full_name,
    )
    db.add(past)
    db.flush()
    titles = ["Ремонт на покрива", "Бюджет за следващата година", "Видеонаблюдение"]
    items = [AgendaItem(meeting_id=past.id, position=i, title=t) for i, t in enumerate(titles)]
    db.add_all(items)
    db.flush()
    answers = {
        "chair": maria.full_name,
        "secretary": georgi.full_name,
        "present": 7,
        "represented_units": 6,
        "proxies": True,
        "proxies_count": 1,
        "proxies_note": None,
        "notes": None,
        "items": [
            {
                "agenda_item_id": str(items[0].id),
                "discussed": True,
                "summary": "Три оферти.",
                "proposal": "Одобрява се ремонтът на покрива.",
                "voted": True,
                "votes_for": 5,
                "votes_against": 1,
                "votes_abstain": 0,
                "result": "ACCEPTED",
                "follow_up": "Предстои организиране на ремонта.",
            },
            {
                "agenda_item_id": str(items[1].id),
                "discussed": True,
                "summary": None,
                "proposal": "Приема се бюджетът.",
                "voted": True,
                "votes_for": 6,
                "votes_against": 0,
                "votes_abstain": 0,
                "result": "ACCEPTED",
                "follow_up": None,
            },
            {
                "agenda_item_id": str(items[2].id),
                "discussed": True,
                "summary": None,
                "proposal": "Поставят се камери на входа.",
                "voted": True,
                "votes_for": 2,
                "votes_against": 4,
                "votes_abstain": 0,
                "result": "REJECTED",
                "follow_up": None,
            },
        ],
    }
    db.add(
        Protocol(
            meeting_id=past.id,
            status=ProtocolStatus.PUBLISHED,
            version=1,
            answers=answers,
            author_id=maria.id,
            author_name=maria.full_name,
            updated_at=utcnow() - timedelta(days=30),
            published_at=utcnow() - timedelta(days=29),
        )
    )
    upcoming = Meeting(
        condominium_id=izgrev.id,
        building_id=building,
        kind=MeetingKind.GENERAL,
        starts_at=(utcnow() + timedelta(days=7)).replace(hour=16, minute=30, second=0, microsecond=0),
        place="Фоайе, вход А",
        format=MeetingFormat.IN_PERSON,
        chair=maria.full_name,
        created_by_id=maria.id,
        created_by_name=maria.full_name,
    )
    db.add(upcoming)
    db.flush()
    db.add_all(
        AgendaItem(meeting_id=upcoming.id, position=i, title=t)
        for i, t in enumerate(
            ["Обсъждане на ремонта на покрива", "Приемане на бюджета", "Поддръжка на асансьора"]
        )
    )
    db.commit()
    return True


def seed_access(db: DbSession) -> bool:
    """A controller record on entrance А of „Липите“ (the one on the model). Once only."""
    lipite = db.scalar(select(Building).where(Building.name == "Сграда „Липите“"))
    if lipite is None:
        return False
    entrance = next(e for e in lipite.entrances if e.name == "А")
    if db.scalar(select(AccessDevice.id).where(AccessDevice.entrance_id == entrance.id)):
        return False
    db.add(AccessDevice(entrance_id=entrance.id, name="Главен вход"))
    db.commit()
    return True


def seed_library(db: DbSession) -> bool:
    """Rules, a technical paper and offers for „Изгрев“, so the documents hub has content. Once only."""
    import hashlib
    from datetime import date as day

    from app.cash.models import Document
    from app.library.models import LibraryCategory, LibraryItem, Offer, OfferTopic
    from app.meetings.documents import Line, to_pdf

    izgrev = db.scalar(select(Condominium).where(Condominium.join_code == "IZGREV55"))
    maria = db.scalar(select(User).where(User.email == "upravitel@example.com"))
    if izgrev is None or maria is None:
        return False
    if db.scalar(select(OfferTopic.id).where(OfferTopic.condominium_id == izgrev.id)):
        return False

    def pdf(title: str, lines: list[str]) -> Document:
        content = to_pdf(
            [Line(title, "title"), Line("Примерен документ с измислени данни (HomEvolve, демо)", "note")]
            + [Line(text) for text in lines],
            title,
        )
        document = Document(
            condominium_id=izgrev.id,
            sha256=hashlib.sha256(content).hexdigest(),
            filename=f"{title}.pdf",
            content_type="application/pdf",
            size=len(content),
            data=content,
            uploaded_by_id=maria.id,
        )
        db.add(document)
        db.flush()
        return document

    for category, title, lines in (
        (
            LibraryCategory.RULES,
            "Правилник за вътрешния ред",
            [
                "1. Тишина от 22:00 до 08:00 и от 14:00 до 16:00 в почивните дни.",
                "2. Входната врата се затваря след всяко влизане.",
                "3. Велосипеди и колички се оставят само в определеното помещение.",
            ],
        ),
        (
            LibraryCategory.TECHNICAL,
            "Паспорт на асансьора",
            ["Товароподемност: 400 кг, 5 души.", "Последен технически преглед: октомври 2026 г."],
        ),
    ):
        document = pdf(title, lines)
        db.add(
            LibraryItem(
                condominium_id=izgrev.id,
                category=category,
                title=title,
                document_id=document.id,
                created_by_id=maria.id,
                created_by_name=maria.full_name,
            )
        )

    roof = OfferTopic(condominium_id=izgrev.id, title="Ремонт на покрива", note="за следващото общо събрание")
    intercom = OfferTopic(condominium_id=izgrev.id, title="Подмяна на домофона", note="избрана на събранието")
    db.add_all([roof, intercom])
    db.flush()
    year = utcnow().year
    for topic, company, cents, until, chosen in (
        (roof, "Строй Инвест ЕООД", 480_000, day(year + 1, 1, 15), None),
        (roof, "Покриви Пловдив ООД", 435_000, day(year + 1, 1, 31), None),
        (roof, "Хидро Експерт", 520_000, day(year + 1, 2, 10), None),
        (intercom, "ТехноКонтрол", 124_000, None, "договор от 10 октомври"),
        (intercom, "Домофони БГ", 139_000, None, None),
    ):
        document = pdf(f"Оферта {company}", [f"{topic.title}: {cents / 100:.2f} € с ДДС."])
        db.add(
            Offer(
                topic_id=topic.id,
                company=company,
                amount_cents=cents,
                valid_until=until,
                document_id=document.id,
                created_by_id=maria.id,
                created_by_name=maria.full_name,
                chosen_at=utcnow() if chosen else None,
                chosen_note=chosen,
            )
        )
    db.commit()
    return True


def main() -> None:
    with get_session_factory()() as db:
        created = seed(db)
        fees = seed_finance(db)
        cash = seed_cash(db)
        cash_fixed = seed_cash_balance(db)
        community = seed_community(db)
        devices = seed_access(db)
        library = seed_library(db)
    print("Demo data created." if created else "Demo data already present; nothing changed.")
    if fees:
        print("Demo fees created.")
    if cash:
        print("Demo cash book created.")
    if cash_fixed:
        print("Demo cash book brought back above zero.")
    if community:
        print("Demo community created.")
    if devices:
        print("Demo entrance controller created.")
    if library:
        print("Demo documents and offers created.")


if __name__ == "__main__":
    main()
