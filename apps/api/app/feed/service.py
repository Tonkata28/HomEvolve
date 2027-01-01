"""„Актуално“: the few things in all my buildings that need me now, newest and most urgent first.

Nothing here is invented: every row comes from the same services as the building's own screens
(my fees, the polls, the meetings), with the same rules and rights, so the numbers always match.
"""

import uuid
from datetime import UTC, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings import access
from app.buildings.models import Condominium
from app.buildings.service import overview
from app.chat.models import Conversation, ConversationKind, Message, MessageKind
from app.community import service as community
from app.db import utcnow
from app.feed.schemas import UpdateOut
from app.finance import reports as finance
from app.meetings import service as meetings

# An announcement is news for two weeks; after that it is only in the chat history.
NEWS_DAYS = 14
# The list stays short: it points to the sections, it does not replace them.
MAX_ROWS = 5


def updates(db: DbSession, user: User) -> list[UpdateOut]:
    """A fixed number of queries, however many buildings, polls and meetings there are: in production
    every query travels to the database and back, and one per row made this list take seconds."""
    names = {b.id: b.name for b in overview(db, user).buildings}
    if not names:
        return []
    mine = access.my_condominiums(db, user, names)
    home = dict(
        db.execute(select(Condominium.id, Condominium.building_id).where(Condominium.id.in_(mine))).all()
    )

    def row(kind, condominium_id: uuid.UUID, **fields) -> UpdateOut:
        building_id = home[condominium_id]
        return _row(kind, building_id, names[building_id], **fields)

    dues = [
        _row("DUE", building_id, names[building_id], amount_cents=amount, overdue=late)
        for building_id, (amount, late) in finance.my_dues(db, user, names).items()
        if amount > 0
    ]
    dues.sort(key=lambda due: (not due.overdue, -(due.amount_cents or 0)))
    polls = [
        row("POLL", poll.condominium_id, text=poll.question, at=poll.closes_at.replace(tzinfo=UTC))
        for poll in community.awaiting_my_vote(db, user, mine)
    ]
    upcoming = [
        row(
            "MEETING",
            meeting.condominium_id,
            meeting_kind=meeting.kind,
            at=meeting.starts_at.replace(tzinfo=UTC),
        )
        for meeting in meetings.upcoming(db, mine)
    ]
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
