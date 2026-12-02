"""Fresh news for the demo: an upcoming meeting and a recent announcement in every demo entrance.

The other seed steps date their meetings from the day they ran, so a few weeks later the
„upcoming“ meetings have passed and „Актуално“ on „Моите сгради“ is empty. This step looks at the
demo as it is today and only fills what is missing:
- an entrance with no upcoming meeting gets one, 9-20 days ahead (the law asks for at least 7);
- a building with no announcement in the last two weeks gets a practical one from its manager.

So a second run right after the first changes nothing, and running `pnpm db:seed` (or
`python -m app.seed` on Heroku) again before a presentation brings the dates up to date.
Everything goes through the same services as the app (rights, notifications, the chat
announcement of a new meeting); only the time of the announcements is moved back a little.
"""

from datetime import UTC, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings.models import Condominium
from app.chat.models import Conversation, ConversationKind, Message, MessageKind
from app.db import utcnow
from app.feed.service import NEWS_DAYS
from app.meetings.models import Meeting, MeetingFormat, MeetingKind

# (join code, manager's e-mail, days ahead, kind, place, agenda)
MEETINGS = [
    (
        "IZGREV55",
        "upravitel@example.com",
        9,
        MeetingKind.GENERAL,
        "Фоайе, вход А",
        ["Ремонт на покрива: избор на фирма", "Бюджет на сградата за 2027 г.", "Почистване на мазетата"],
    ),
    (
        "LIPITEA7",
        "upravitel.a@example.com",
        13,
        MeetingKind.GENERAL,
        "Фоайе, вход А",
        ["Видеонаблюдение на входа", "Смяна на домофонната система"],
    ),
    (
        "LIPITEB7",
        "upravitel@example.com",
        20,
        MeetingKind.EXTRAORDINARY,
        "Фоайе, вход Б",
        ["Спешен ремонт на асансьора", "Временна вноска за ремонта"],
    ),
]

# (join code of a condominium in the building, manager's e-mail, text, hours ago)
NEWS = [
    (
        "IZGREV55",
        "upravitel@example.com",
        "В четвъртък от 9:00 до 13:00 ч. водата ще бъде спряна заради ремонт на щранга.",
        5,
    ),
    (
        "LIPITEA7",
        "upravitel.a@example.com",
        "Почистването на стълбището се мести за петък. Моля, освободете площадките.",
        28,
    ),
]


def seed_news(db: DbSession) -> list[str]:
    from app.chat import service as chat
    from app.meetings import service as meetings
    from app.meetings.schemas import MeetingIn

    users = {u.email: u for u in db.scalars(select(User))}
    done: list[str] = []
    now = utcnow()

    for code, email, days, kind, place, agenda in MEETINGS:
        condominium = db.scalar(select(Condominium).where(Condominium.join_code == code))
        manager = users.get(email)
        if condominium is None or manager is None or _has_upcoming(db, condominium):
            continue
        starts = (now + timedelta(days=days)).replace(hour=16, minute=30, second=0, microsecond=0)
        meetings.plan(
            db,
            manager,
            condominium.building_id,
            MeetingIn(
                condominium_id=condominium.id,
                kind=kind,
                starts_at=starts.replace(tzinfo=UTC),
                place=place,
                format=MeetingFormat.IN_PERSON,
                chair=manager.full_name,
                agenda=agenda,
            ),
        )
        # Convened two days ago, as a manager would, so it is not the newest thing in the chat.
        _backdate_newest_announcement(db, condominium.building_id, timedelta(days=2))
        done.append(f"събрание ({code})")

    for code, email, text, hours in NEWS:
        condominium = db.scalar(select(Condominium).where(Condominium.join_code == code))
        manager = users.get(email)
        if condominium is None or manager is None or _has_text(db, condominium.building_id, text):
            continue
        chat.post_announcement(db, manager, condominium.building_id, text)
        _backdate_newest_announcement(db, condominium.building_id, timedelta(hours=hours))
        done.append(f"обявление ({code})")

    db.commit()
    return done


def _has_upcoming(db: DbSession, condominium: Condominium) -> bool:
    return bool(
        db.scalar(
            select(Meeting.id).where(
                Meeting.condominium_id == condominium.id,
                Meeting.cancelled_at.is_(None),
                Meeting.starts_at > utcnow() + timedelta(days=2),
            )
        )
    )


def _announcements(building_id):
    return (
        select(Message)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(
            Conversation.building_id == building_id,
            Conversation.kind == ConversationKind.BUILDING,
            Message.kind == MessageKind.ANNOUNCEMENT,
        )
    )


def _has_text(db: DbSession, building_id, text: str) -> bool:
    """This announcement is already there and still counts as news."""
    since = utcnow() - timedelta(days=NEWS_DAYS - 3)
    query = _announcements(building_id).where(Message.text == text, Message.created_at > since)
    return db.scalar(query) is not None


def _backdate_newest_announcement(db: DbSession, building_id, by: timedelta) -> None:
    newest = db.scalar(_announcements(building_id).order_by(Message.created_at.desc()).limit(1))
    if newest is not None:
        newest.created_at = newest.created_at - by
        db.commit()
