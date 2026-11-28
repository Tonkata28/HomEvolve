"""More life in the demo buildings, so every screen has something real to show.

Run with the rest of the demo data (`pnpm db:seed`, or `python -m app.seed` on Heroku). It adds,
once (a second run changes nothing):
- seven more residents (same demo password) in „Липите“ Б and „Изгрев“;
- building chats with conversations spread over the last two weeks, direct chats and a group;
- open and closed polls with votes; signals in every state;
- meetings that show the protocol assistant from every side: a discussion without decisions
  (published), an extraordinary meeting with an unfinished draft, a general meeting that has
  just passed with no protocol yet (start the assistant here), and an upcoming one.

Everything goes through the same services the app uses (rights, notifications, the rule that
a decision needs a vote). Only times are moved into the past afterwards, because the services
always write "now".
"""

import uuid
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings.models import Condominium, Unit
from app.buildings.setup import find_unit
from app.db import utcnow

# The last agenda item created below; when it exists, everything before it does too.
MARKER = "Договор с фирмата за асансьора"


def _ago(days: float, hour: int | None = None, minute: int = 0) -> datetime:
    """A moment `days` ago, optionally at a given hour (UTC, as the columns store it)."""
    moment = utcnow() - timedelta(days=days)
    if hour is not None:
        moment = moment.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return moment


def seed_life(db: DbSession) -> bool:
    from app.chat import service as chat
    from app.chat.models import Conversation, Message
    from app.chat.schemas import GroupIn, MessageIn
    from app.community import service as community
    from app.community.models import Issue, Poll
    from app.community.schemas import IssueIn, PollIn, StatusIn
    from app.meetings.models import AgendaItem, Meeting, MeetingFormat, MeetingKind, Protocol, ProtocolStatus
    from app.seed import demo_user, make_owner, make_tenant

    if db.scalar(select(AgendaItem.id).where(AgendaItem.title == MARKER)):
        return False
    izgrev = db.scalar(select(Condominium).where(Condominium.join_code == "IZGREV55"))
    lipite_b = db.scalar(select(Condominium).where(Condominium.join_code == "LIPITEB7"))
    users = {u.email: u for u in db.scalars(select(User))}
    maria = users.get("upravitel@example.com")
    georgi = users.get("sobstvenik@example.com")
    elena = users.get("naematel@example.com")
    if not (izgrev and lipite_b and maria and georgi and elena):
        return False

    def unit(condominium: Condominium, entrance: str, number: str) -> Unit:
        return find_unit(db, condominium, entrance, number)

    # ── people ──
    fresh: set[str] = set()

    def person(email: str, name: str) -> User:
        existing = db.scalar(select(User).where(User.email == email))
        if existing is not None:
            return existing
        fresh.add(email)
        return demo_user(db, email, name)

    stoyan = person("stoyan.genov@example.com", "Стоян Генов")
    vesela = person("vesela.todorova@example.com", "Весела Тодорова")
    boris = person("boris.angelov@example.com", "Борис Ангелов")
    petar = person("petar.kolev@example.com", "Петър Колев")
    desi = person("desislava.marinova@example.com", "Десислава Маринова")
    nikolay = person("nikolay.stefanov@example.com", "Николай Стефанов")
    radka = person("radka.ivanova@example.com", "Радка Иванова")
    for who, link, condominium, entrance, number in (
        (stoyan, make_owner, izgrev, "А", "5"),
        (vesela, make_owner, izgrev, "А", "7"),
        (boris, make_tenant, izgrev, "А", "8"),
        (petar, make_owner, lipite_b, "Б", "4"),
        (desi, make_owner, lipite_b, "Б", "6"),
        (nikolay, make_tenant, lipite_b, "Б", "9"),
        (radka, make_owner, lipite_b, "Б", "11"),
    ):
        if who.email in fresh:  # an account from a run that stopped half-way already has its link
            link(db, who, unit(condominium, entrance, number))
    # Most demo people share where they live and how to reach them, so the contact cards have
    # something to show. Елена shares nothing: her card shows what privacy looks like (CONTACTS01).
    for who, phone in (
        (maria, "+359888100200"),
        (georgi, "+359888300400"),
        (stoyan, "+359887111222"),
        (vesela, None),
        (boris, None),
        (petar, "+359899555666"),
        (desi, None),
        (nikolay, None),
        (radka, "+359878777888"),
    ):
        who.share_entrance = who.share_unit = who.share_email = True
        if phone:
            who.phone = phone
            who.share_phone = True
    db.commit()

    from app.notifications.models import Notification

    def _backdate_notices(
        key: str, object_id: uuid.UUID, when: datetime, changes: dict | None = None
    ) -> None:
        """Notifications about a backdated poll or signal get its time; old ones count as read."""
        for notice in db.scalars(
            select(Notification).where(Notification.params[key].astext == str(object_id))
        ):
            notice.created_at = when
            if changes:
                notice.params = {**notice.params, **changes}
            if when < utcnow() - timedelta(days=2):
                notice.read_at = when + timedelta(hours=3)

    # ── chats ──
    def say(user: User, conversation_id: uuid.UUID, text: str, when: datetime) -> None:
        client_id = uuid.uuid4()
        chat.send(db, user, conversation_id, MessageIn(client_id=client_id, text=text))
        _backdate_message(user, client_id, conversation_id, when)

    def say_direct(user: User, building_id: uuid.UUID, other: User, text: str, when: datetime) -> None:
        client_id = uuid.uuid4()
        sent = chat.send_direct(db, user, building_id, other.id, MessageIn(client_id=client_id, text=text))
        _backdate_message(user, client_id, sent.conversation_id, when)

    def _backdate_message(
        user: User, client_id: uuid.UUID, conversation_id: uuid.UUID, when: datetime
    ) -> None:
        message = db.scalar(
            select(Message).where(Message.sender_id == user.id, Message.client_id == client_id)
        )
        message.created_at = when
        conversation = db.get(Conversation, conversation_id)
        if conversation.last_message_at is None or conversation.last_message_at < when:
            conversation.last_message_at = when
        # Messages written after "now" by the earlier seed stay the newest; the rest keep order.
        db.commit()

    izgrev_chat = chat._building_chat(db, izgrev.building_id).id
    for who, days, hour, minute, text in (
        (stoyan, 13, 7, 40, "Добро утро! Някой друг ли няма топла вода от снощи?"),
        (vesela, 13, 7, 52, "При нас има, но е хладка. Бойлерът в мазето ли е общ?"),
        (maria, 13, 8, 15, "Не е общ, всеки апартамент има свой. Стояне, провери бушона на бойлера."),
        (stoyan, 13, 9, 2, "Беше бушонът 🙈 Благодаря!"),
        (boris, 11, 18, 30, "Здравейте, нов съм в ап. 8. Кога се изнася боклукът?"),
        (georgi, 11, 18, 41, "Добре дошъл! Контейнерите се изпразват вторник и петък сутрин."),
        (maria, 11, 19, 5, "Добре дошъл, Борисе! В „Документи“ има правилника за вътрешния ред."),
        (vesela, 9, 20, 12, "Асансьорът пак тропа между 3 и 4 етаж. Само на мен ли ми прави впечатление?"),
        (elena, 9, 20, 30, "И аз го чух вчера. Звучи като че нещо се трие."),
        (maria, 9, 21, 0, "Подадох заявка към сервиза. Идват в понеделник между 10 и 12 ч."),
        (maria, 7, 13, 10, "Сервизът смени ролката на вратата на асансьора. Вече не трябва да тропа."),
        (vesela, 7, 13, 25, "Супер, благодаря за бързината!"),
        (georgi, 5, 9, 0, "Имам три оферти за покрива. Ще ги кача в „Документи“ → „Оферти“."),
        (stoyan, 5, 9, 20, "Разликата в цената голяма ли е?"),
        (georgi, 5, 9, 31, "Между 4 200 и 6 100 евро. Най-евтината е без гаранция за хидроизолацията."),
        (maria, 5, 10, 0, "Ще ги обсъдим на общото събрание. Поканата е в „Събрания“."),
        (boris, 3, 17, 45, "Пред входа пак е паркирала кола на чужд човек и блокира гаража."),
        (stoyan, 3, 17, 50, "Записах номера. Ако се повтори, ще звъннем на общината."),
        (vesela, 2, 19, 15, "Предлагам да украсим входа за Коледа. Имам лампички от миналата година."),
        (elena, 2, 19, 22, "Чудесна идея! Мога да донеса елхичка за фоайето."),
        (maria, 2, 19, 40, "Пуснах анкета, за да видим какво мислят всички."),
        (georgi, 1, 8, 5, "Стълбището е измито, благодаря на фирмата. 👍"),
    ):
        say(who, izgrev_chat, text, _ago(days, hour, minute))

    lipite_chat = chat._building_chat(db, lipite_b.building_id).id
    for who, days, hour, minute, text in (
        (petar, 12, 8, 30, "Здравейте, съседи от вход Б! Радвам се, че вече имаме общ чат."),
        (radka, 12, 9, 10, "Здравейте! Най-сетне няма да лепим бележки по асансьора 😄"),
        (desi, 10, 21, 5, "Някой да е виждал малка сива котка? Избягала е от 6-ти етаж."),
        (nikolay, 10, 21, 20, "Видях една сива котка в мазето преди час."),
        (desi, 10, 21, 48, "Намерих я! Благодаря, Николай!"),
        (maria, 8, 12, 0, "Пощенските кутии на вход Б ще бъдат сменени следващата седмица."),
        (radka, 8, 12, 30, "Ще ни трябват ли нови ключове?"),
        (maria, 8, 12, 45, "Да, всеки получава два ключа. Ще ги раздам в четвъртък вечерта."),
        (petar, 6, 18, 0, "Колелото ми не се побира в мазето. Можем ли да сложим велостойка отпред?"),
        (nikolay, 6, 18, 20, "Подкрепям! И аз карам колело."),
        (maria, 6, 18, 40, "Пускам анкета за велостойката."),
        (desi, 4, 10, 15, "Стълбището е доста износено. Може ли да го боядисаме тази пролет?"),
        (radka, 4, 10, 40, "Да, но да изберем по-светъл цвят. Сега е тъмно."),
        (maria, 4, 11, 0, "Ще го включа в дневния ред на следващото събрание."),
        (petar, 1, 20, 0, "Някой да има номер на техник за домофони? Нашият не звъни."),
        (maria, 1, 20, 15, "В „Сграда“ → „За сградата“ → „Поддръжка и контакти“ е фирмата за домофона."),
    ):
        say(who, lipite_chat, text, _ago(days, hour, minute))

    say_direct(
        stoyan,
        izgrev.building_id,
        maria,
        "Здравей, Мария! Може ли да вземеш и моя ключ от мазето?",
        _ago(6, 16, 10),
    )
    say_direct(
        maria, izgrev.building_id, stoyan, "Разбира се, оставям го в пощенската ти кутия.", _ago(6, 16, 30)
    )
    say_direct(
        vesela, izgrev.building_id, georgi, "Георги, офертите за покрива включват ли улуците?", _ago(4, 12, 0)
    )
    say_direct(
        georgi, izgrev.building_id, vesela, "Само втората. Ще питам другите две фирми.", _ago(4, 12, 20)
    )
    say_direct(
        petar,
        lipite_b.building_id,
        maria,
        "Здравейте! Таксата за асансьор включва ли годишния преглед?",
        _ago(3, 9, 0),
    )
    say_direct(maria, lipite_b.building_id, petar, "Да, прегледът е в договора със сервиза.", _ago(3, 9, 35))

    group = chat.create_group(
        db,
        vesela,
        izgrev.building_id,
        GroupIn(name="Коледна украса", member_ids=[elena.id, stoyan.id, georgi.id]),
    )
    for who, days, hour, text in (
        (vesela, 2, 20, "Направих група за украсата, за да не пълним общия чат."),
        (elena, 2, 20, "Елхата е 1,5 м. Ще стане ли във фоайето?"),
        (stoyan, 1, 18, "Ще стане до пощенските кутии. Мога да помогна в събота."),
        (georgi, 1, 19, "Аз ще донеса удължител и тиксо."),
    ):
        say(who, group.id, text, _ago(days, hour))

    # ── the house book: area and ideal parts of every unit (ЗУЕС чл. 7, ал. 2, т. 1-2) ──
    # Areas vary by apartment; the ideal parts follow the area and add up to exactly 100 % in each
    # condominium (the last unit takes the rounding remainder).
    from decimal import Decimal

    from app.finance.charges import units_of as condominium_units

    lipite_a = db.scalar(select(Condominium).where(Condominium.join_code == "LIPITEA7"))
    for condominium in (izgrev, lipite_a, lipite_b):
        if condominium is None:
            continue
        units = condominium_units(db, condominium.id)
        if not units or any(u.ideal_parts is not None for u in units):
            continue
        areas = [Decimal(str(58 + (i * 7) % 31 + (0.5 if i % 2 else 0))) for i in range(len(units))]
        total = sum(areas)
        parts = [(a * 100 / total).quantize(Decimal("0.001")) for a in areas]
        parts[-1] += Decimal("100.000") - sum(parts)
        for unit, area, part in zip(units, areas, parts, strict=True):
            unit.purpose = "APARTMENT"
            unit.area_m2 = area
            unit.ideal_parts = part
    db.commit()

    # ── older fee months, so the „Месечни такси“ chart has a history (Figma 841:1522) ──
    # The fees started lower and grew: 35 € a month, then 40 €, then today's 45 €. Only the
    # repair fund changed. All older months are paid.
    from app.finance.charges import this_month, units_of
    from app.finance.models import Charge, FeeCategory, FeeRule
    from app.seed import _demo_payment

    def months_back(count: int) -> date:
        month = this_month()
        for _ in range(count):
            month = (month - timedelta(days=1)).replace(day=1)
        return month

    for condominium in (izgrev, lipite_b):
        rules = {
            r.category: r for r in db.scalars(select(FeeRule).where(FeeRule.condominium_id == condominium.id))
        }
        if not rules:
            continue
        for back, fund in ((5, 500), (4, 500), (3, 1000), (2, 1000)):
            month = months_back(back)
            # A database seeded earlier may already have this month: never charge it twice.
            if db.scalar(
                select(Charge.id)
                .where(Charge.condominium_id == condominium.id, Charge.period == month)
                .limit(1)
            ):
                continue
            for unit in units_of(db, condominium.id):
                for category, rule in rules.items():
                    amount = fund if category == FeeCategory.REPAIR_FUND else rule.amount_cents
                    db.add(
                        Charge(
                            condominium_id=condominium.id,
                            unit_id=unit.id,
                            fee_rule_id=rule.id,
                            category=category,
                            period=month,
                            due_date=month.replace(day=rule.due_day),
                            amount_cents=amount,
                        )
                    )
                db.flush()
                _demo_payment(db, unit.id, month)
        db.commit()

    # ── polls ──
    def poll(
        user: User,
        building_id: uuid.UUID,
        condominium: Condominium,
        question: str,
        options: list[str],
        votes: list[tuple[User, int]],
        *,
        days: int,
        created_days_ago: float,
    ) -> None:
        """Created `created_days_ago`; it has closed on its own once that is longer than `days`."""
        created = community.create_poll(
            db,
            user,
            building_id,
            PollIn(condominium_id=condominium.id, question=question, options=options, days=days),
        )
        for voter, choice in votes:
            community.vote(db, voter, created.id, created.options[choice].id)
        record = db.get(Poll, created.id)
        record.created_at = _ago(created_days_ago)
        record.closes_at = record.created_at + timedelta(days=days)
        # Its "Нова анкета" notifications move with it: same time, the real deadline, and read
        # already when the poll is long over.
        _backdate_notices("pollId", record.id, record.created_at, {"closesAt": record.closes_at.isoformat()})
        db.commit()

    poll(
        maria,
        izgrev.building_id,
        izgrev,
        "Да украсим ли входа за Коледа?",
        ["Да", "Не", "Все ми е едно"],
        [(vesela, 0), (stoyan, 0), (georgi, 2)],
        days=5,
        created_days_ago=2,
    )
    poll(
        maria,
        izgrev.building_id,
        izgrev,
        "Кога да е пролетното почистване на мазето?",
        ["Събота сутрин", "Неделя следобед", "Делничен ден вечер"],
        [(stoyan, 0), (vesela, 0)],
        days=10,
        created_days_ago=1,
    )
    poll(
        maria,
        izgrev.building_id,
        izgrev,
        "Да сменим ли фирмата за почистване на стълбището?",
        ["Да, търсим нова", "Не, доволни сме"],
        [(georgi, 1), (stoyan, 1), (vesela, 0)],
        days=7,
        created_days_ago=20,
    )
    poll(
        maria,
        lipite_b.building_id,
        lipite_b,
        "Да поставим ли велостойка пред вход Б?",
        ["Да", "Не"],
        [(petar, 0), (radka, 1)],
        days=7,
        created_days_ago=6,
    )
    poll(
        maria,
        lipite_b.building_id,
        lipite_b,
        "Какъв цвят да е стълбището след боядисване?",
        ["Светлобежово", "Светлосиво", "Бяло"],
        [(desi, 0), (radka, 0), (petar, 1)],
        days=5,
        created_days_ago=15,
    )

    # ── signals ──
    def signal(
        author: User,
        building_id: uuid.UUID,
        title: str,
        text: str,
        entrance: str,
        floor: int | None,
        days: float,
        status: str | None = None,
        note: str | None = None,
        confirmers: tuple[User, ...] = (),
    ) -> None:
        created = community.report(
            db, author, building_id, IssueIn(title=title, description=text, entrance=entrance, floor=floor)
        )
        for other in confirmers:
            community.confirm(db, other, created.id, True)
        if status:
            community.set_status(db, maria, created.id, StatusIn(status=status, note=note))
        record = db.get(Issue, created.id)
        record.created_at = _ago(days)
        # The last change came some time after the report (a status, a note), never "now".
        record.updated_at = _ago(max(days - 1, 0.2)) if status else record.created_at
        if record.closed_at is not None:
            record.closed_at = record.updated_at
        _backdate_notices("issueId", record.id, record.updated_at)
        db.commit()

    signal(
        vesela,
        izgrev.building_id,
        "Асансьорът тропа",
        "Между 3 и 4 етаж асансьорът тропа и се друса.",
        "А",
        3,
        9,
        "RESOLVED",
        "Сервизът смени ролката на вратата.",
        (elena, stoyan),
    )
    signal(
        boris,
        izgrev.building_id,
        "Чужда кола блокира гаража",
        "Автомобил без стикер паркира пред гаража.",
        "А",
        None,
        3,
        None,
        None,
        (stoyan,),
    )
    signal(
        stoyan,
        izgrev.building_id,
        "Влага в мазето",
        "На стената до водомерите има петно от влага.",
        "А",
        -1,
        12,
        "IN_PROGRESS",
        "Огледано е. Чакаме оферта от ВиК техник.",
    )
    signal(
        desi,
        lipite_b.building_id,
        "Пощенските кутии не се заключват",
        "Три кутии на вход Б са без брави.",
        "Б",
        1,
        9,
        "IN_PROGRESS",
        "Нови кутии са поръчани.",
        (radka,),
    )
    signal(
        petar,
        lipite_b.building_id,
        "Домофонът не звъни",
        "Домофонът в ап. 4 не звъни, само свети.",
        "Б",
        2,
        1,
    )

    # ── meetings ──
    def meeting(
        condominium: Condominium,
        kind: MeetingKind,
        starts: datetime,
        place: str,
        agenda: list[str],
        fmt: MeetingFormat = MeetingFormat.IN_PERSON,
        secretary: str | None = None,
    ) -> tuple[Meeting, list]:
        record = Meeting(
            condominium_id=condominium.id,
            building_id=condominium.building_id,
            kind=kind,
            starts_at=starts,
            place=place,
            format=fmt,
            chair=maria.full_name,
            secretary=secretary,
            created_by_id=maria.id,
            created_by_name=maria.full_name,
        )
        db.add(record)
        db.flush()
        items = [AgendaItem(meeting_id=record.id, position=i, title=t) for i, t in enumerate(agenda)]
        db.add_all(items)
        db.flush()
        return record, items

    def item(
        agenda_item,
        *,
        summary=None,
        proposal=None,
        votes=None,
        result="NO_DECISION",
        follow_up=None,
        discussed=True,
    ) -> dict:
        voted = votes is not None
        return {
            "agenda_item_id": str(agenda_item.id),
            "discussed": discussed,
            "summary": summary,
            "proposal": proposal,
            "voted": voted,
            "votes_for": votes[0] if voted else None,
            "votes_against": votes[1] if voted else None,
            "votes_abstain": votes[2] if voted else None,
            "result": result,
            "follow_up": follow_up,
        }

    # 1. A discussion (not a general meeting): talked through, no votes, no decisions (MEET04, MEET07).
    talk, talk_items = meeting(
        izgrev,
        MeetingKind.DISCUSSION,
        _ago(18, 17, 0),
        "Онлайн, Google Meet",
        ["Паркиране в двора", "Правила за домашните любимци"],
        MeetingFormat.ONLINE,
        georgi.full_name,
    )
    db.add(
        Protocol(
            meeting_id=talk.id,
            status=ProtocolStatus.PUBLISHED,
            version=2,
            answers={
                "chair": maria.full_name,
                "secretary": georgi.full_name,
                "present": 6,
                "represented_units": 5,
                "proxies": False,
                "proxies_count": 0,
                "proxies_note": None,
                "notes": "Обсъждане без решения. Темите ще влязат в дневния ред на общото събрание.",
                "items": [
                    item(
                        talk_items[0],
                        summary="Предложени са номерирани места и стикери за живущите. "
                        "Двама собственици искат място за гости.",
                        follow_up="Георги ще събере оферти за стикери.",
                    ),
                    item(
                        talk_items[1],
                        summary="Обсъдено е разхождането на кучета в двора. Повечето са за "
                        "отделен ъгъл, който да се почиства от собствениците.",
                    ),
                ],
            },
            author_id=maria.id,
            author_name=maria.full_name,
            updated_at=_ago(17),
            published_at=_ago(17),
        )
    )

    # 2. An extraordinary meeting with a draft the manager has not finished (continue the assistant here).
    leak, leak_items = meeting(
        izgrev,
        MeetingKind.EXTRAORDINARY,
        _ago(4, 18, 30),
        "Фоайе, вход А",
        ["Авария на водопровода в мазето", "Спешен ремонт и разпределение на разходите", "Разни"],
        secretary=stoyan.full_name,
    )
    db.add(
        Protocol(
            meeting_id=leak.id,
            status=ProtocolStatus.DRAFT,
            version=1,
            answers={
                "chair": maria.full_name,
                "secretary": stoyan.full_name,
                "present": 8,
                "represented_units": 7,
                "proxies": True,
                "proxies_count": 1,
                "proxies_note": "Пълномощно от собственика на ап. 1",
                "notes": None,
                "items": [
                    item(
                        leak_items[0],
                        summary="спукана тръба до водомерите, водата е спряна от ВиК, техник е "
                        "огледал, трябва да се смени цял участък около 6 метра",
                        proposal="да се смени участъкът от тръбата веднага",
                        votes=(7, 0, 1),
                        result="ACCEPTED",
                        follow_up="мария вика техник до петък",
                    ),
                ],
            },
            author_id=maria.id,
            author_name=maria.full_name,
            updated_at=_ago(3),
            published_at=None,
        )
    )

    # 3. A general meeting two days ago, no protocol yet: the place to start the assistant from scratch.
    meeting(
        lipite_b,
        MeetingKind.GENERAL,
        _ago(2, 18, 0),
        "Фоайе, вход Б",
        ["Боядисване на стълбището", "Велостойка пред входа", "Смяна на пощенските кутии"],
        secretary=radka.full_name,
    )

    # 4. An upcoming meeting for „Липите“ Б.
    meeting(
        lipite_b,
        MeetingKind.GENERAL,
        (utcnow() + timedelta(days=10)).replace(hour=16, minute=0, second=0, microsecond=0),
        "Фоайе, вход Б",
        ["Годишен отчет на касата", "Бюджет за 2027 г.", "Договор с фирмата за асансьора"],
    )
    db.commit()
    return True
