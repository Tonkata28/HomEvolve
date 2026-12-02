"""„Актуално“: the few things in all my buildings that need me now, newest and most urgent first.

Nothing here is invented: every row comes from the same services as the building's own screens
(my fees, the polls, the meetings), with the same rights, so the numbers always match. A building
where one part answers „не е намерено“ (for example, a manager who owns nothing has no fees) is
simply left out of that part.
"""

import uuid
from collections.abc import Callable
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings.service import overview
from app.chat.models import Conversation, ConversationKind, Message, MessageKind
from app.community import service as community
from app.db import utcnow
from app.errors import ApiError
from app.feed.schemas import UpdateOut
from app.finance import reports as finance
from app.meetings import service as meetings

# An announcement is news for two weeks; after that it is only in the chat history.
NEWS_DAYS = 14
# The list stays short: it points to the sections, it does not replace them.
MAX_ROWS = 5


def updates(db: DbSession, user: User) -> list[UpdateOut]:
    buildings = overview(db, user).buildings
    names = {b.id: b.name for b in buildings}
    dues: list[UpdateOut] = []
    polls: list[UpdateOut] = []
    upcoming: list[UpdateOut] = []

    for building_id, name in names.items():
        mine = _or_none(finance.my_finance, db, user, building_id)
        if mine is not None:
            amount = sum(unit.due_cents for unit in mine.units)
            if amount > 0:
                late = any(unit.overdue_months > 0 for unit in mine.units)
                dues.append(_row("DUE", building_id, name, amount_cents=amount, overdue=late))

        for poll in _or_none(community.polls, db, user, building_id) or []:
            if not poll.closed and poll.can_vote and poll.my_option_id is None:
                polls.append(_row("POLL", building_id, name, text=poll.question, at=poll.closes_at))

        for meeting in _or_none(meetings.meetings, db, user, building_id) or []:
            if meeting.upcoming and not meeting.cancelled:
                upcoming.append(
                    _row("MEETING", building_id, name, meeting_kind=meeting.kind, at=meeting.starts_at)
                )

    dues.sort(key=lambda row: (not row.overdue, -(row.amount_cents or 0)))
    polls.sort(key=lambda row: row.at)
    upcoming.sort(key=lambda row: row.at)
    return _pick([dues, polls, upcoming, _news(db, names)])


def _pick(groups: list[list[UpdateOut]]) -> list[UpdateOut]:
    """At most MAX_ROWS rows, taken in turns (the first of each kind, then the second…), so one busy
    kind cannot push out the others. Shown grouped: fees, polls, meetings, announcements."""
    taken = [0] * len(groups)
    left = MAX_ROWS
    for round_ in range(MAX_ROWS):
        for i, group in enumerate(groups):
            if left and round_ < len(group):
                taken[i] += 1
                left -= 1
    return [row for group, count in zip(groups, taken, strict=True) for row in group[:count]]


def _news(db: DbSession, names: dict[uuid.UUID, str]) -> list[UpdateOut]:
    """The newest announcement of each building from the last two weeks, newest first.

    Announcements live in the building chat, which every member of the building sees, so the
    buildings from my overview are exactly the ones whose announcements I may read.
    """
    if not names:
        return []
    rows = db.execute(
        select(Message, Conversation.building_id)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(
            Conversation.building_id.in_(names),
            Conversation.kind == ConversationKind.BUILDING,
            Message.kind == MessageKind.ANNOUNCEMENT,
            Message.hidden_at.is_(None),
            Message.created_at > utcnow() - timedelta(days=NEWS_DAYS),
        )
        .order_by(Message.created_at.desc())
    ).all()
    news: list[UpdateOut] = []
    seen: set[uuid.UUID] = set()
    for message, building_id in rows:
        if building_id in seen:
            continue
        seen.add(building_id)
        news.append(
            _row(
                "ANNOUNCEMENT",
                building_id,
                names[building_id],
                text=message.text,
                at=message.created_at,
                conversation_id=message.conversation_id,
            )
        )
    return news


def _row(kind, building_id: uuid.UUID, name: str, **fields) -> UpdateOut:
    return UpdateOut(kind=kind, building_id=building_id, building_name=name, **fields)


def _or_none[T](read: Callable[..., T], *args) -> T | None:
    try:
        return read(*args)
    except ApiError:
        return None
