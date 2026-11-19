"""What happens to a person's data when they delete their account (Google Play, GDPR art. 17).

The account itself (name, e-mail, password, sessions, settings, pending requests) is deleted.
Around it, three kinds of records stay, each for a reason:

- **Ownership of an apartment** stays with the name from the house book: the condominium must
  keep its register of owners by law (ЗУЕС), and the owner still owes the fees. The record is
  simply no longer linked to an account, as for owners who never registered.
- **Money records** (payments, the cash book, expenses) stay unchanged: accounting law requires
  them, and the database refuses to change them anyway (append-only triggers).
- **Published protocols** stay as published: they are the official record of a general meeting.

Everything else that copied the person's name (signals, polls, meetings they scheduled) shows
"Изтрит потребител" instead, the way the chat already shows their messages. Roles end at once:
someone without an account cannot manage an entrance or live in an apartment through the app.
"""

from sqlalchemy import exists, select, update
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings.models import (
    Condominium,
    CondominiumStatus,
    MemberRole,
    Membership,
    Occupancy,
    Ownership,
    Person,
)
from app.community.models import Issue, IssueEvent, IssueWithdrawal, Poll
from app.db import utcnow
from app.meetings.models import Meeting

DELETED_USER = "Изтрит потребител"


def erase(db: DbSession, user: User) -> None:
    """Anonymizes and ends everything around the account, then deletes it. The caller commits."""
    now = utcnow()
    person = db.scalar(select(Person).where(Person.user_id == user.id))
    if person is not None:
        managed = list(
            db.scalars(
                select(Membership.condominium_id).where(
                    Membership.person_id == person.id,
                    Membership.role == MemberRole.MANAGER,
                    Membership.ended_at.is_(None),
                )
            )
        )
        for table in (Membership, Occupancy):
            db.execute(
                update(table)
                .where(table.person_id == person.id, table.ended_at.is_(None))
                .values(ended_at=now)
            )
        # An entrance left without any manager waits for a new one (an invite or a join request).
        for condominium_id in managed:
            if not db.scalar(
                select(
                    exists().where(
                        Membership.condominium_id == condominium_id,
                        Membership.role == MemberRole.MANAGER,
                        Membership.ended_at.is_(None),
                    )
                )
            ):
                db.execute(
                    update(Condominium)
                    .where(Condominium.id == condominium_id, Condominium.status == CondominiumStatus.ACTIVE)
                    .values(status=CondominiumStatus.AWAITING_MANAGER)
                )
        owns = db.scalar(
            select(exists().where(Ownership.person_id == person.id, Ownership.ended_at.is_(None)))
        )
        if not owns:
            person.full_name = DELETED_USER

    for table, user_column, name_column in (
        (Issue, Issue.author_id, "author_name"),
        (IssueEvent, IssueEvent.user_id, "user_name"),
        (IssueWithdrawal, IssueWithdrawal.requester_id, "requester_name"),
        (Poll, Poll.created_by_id, "created_by_name"),
        (Meeting, Meeting.created_by_id, "created_by_name"),
    ):
        db.execute(update(table).where(user_column == user.id).values({name_column: DELETED_USER}))

    db.delete(user)
