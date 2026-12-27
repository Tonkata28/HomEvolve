"""Notifications that come from the clock, not from someone's action; they run even when nobody has
the app open: a poll's final 24 hours, a poll whose deadline passed (its results), a meeting
that starts within the hour, and automatic reminders about unpaid fees (finance/reminders.py)."""

import asyncio
import logging
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select, text
from sqlalchemy.orm import Session as DbSession

from app.buildings.models import Building
from app.community.models import Poll
from app.db import get_session_factory, utcnow
from app.meetings.models import Meeting
from app.notifications.models import Notification
from app.notifications.service import Kind, condominium_user_ids, notify

logger = logging.getLogger("homevolve.reminders")
# The free Neon plan pauses the database after 5 idle minutes and allows 100 compute hours a month.
# Checking every minute kept it awake day and night and used them up. Keep this well above
# 5 minutes, and at most half of MEETING_LEAD, so every meeting is still caught in time.
INTERVAL_SECONDS = 30 * 60
# Results of a poll that ended up to this long ago are still news (the server may have been asleep).
RECENT = timedelta(hours=6)
MEETING_LEAD = timedelta(hours=1)


def poll_deadlines(db: DbSession, now: datetime | None = None) -> None:
    now = now or utcnow()
    # Coordinates workers/dynos and releases automatically on commit/rollback.
    if not db.scalar(text("SELECT pg_try_advisory_xact_lock(80451290)")):
        db.rollback()
        return
    polls = db.scalars(
        select(Poll)
        .join(Building, Building.id == Poll.building_id)
        .where(
            Building.deleted_at.is_(None),
            Poll.closed_at.is_(None),
            Poll.closes_at > now,
            Poll.closes_at <= now + timedelta(hours=24),
            # Do not send both 'new poll' and its reminder at creation.
            Poll.created_at <= now - timedelta(hours=1),
        )
    ).all()
    for poll in polls:
        already = set(
            db.scalars(
                select(Notification.user_id).where(
                    Notification.kind == Kind.POLL_DEADLINE.value,
                    Notification.params["pollId"].astext == str(poll.id),
                )
            )
        )
        notify(
            db,
            condominium_user_ids(db, poll.condominium_id) - already,
            poll.building_id,
            Kind.POLL_DEADLINE,
            {"pollId": str(poll.id), "question": poll.question, "closesAt": poll.closes_at.isoformat()},
        )
    db.commit()


def _already(db: DbSession, kind: Kind, key: str, value: uuid.UUID) -> set[uuid.UUID]:
    return set(
        db.scalars(
            select(Notification.user_id).where(
                Notification.kind == kind.value, Notification.params[key].astext == str(value)
            )
        )
    )


def poll_results(db: DbSession, now: datetime | None = None) -> None:
    """A poll whose deadline just passed: its results are in. A poll the manager closed earlier
    already told everyone (community/service.py); old polls from before this existed stay quiet."""
    now = now or utcnow()
    if not db.scalar(text("SELECT pg_try_advisory_xact_lock(80451291)")):
        db.rollback()
        return
    polls = db.scalars(
        select(Poll)
        .join(Building, Building.id == Poll.building_id)
        .where(
            Building.deleted_at.is_(None),
            Poll.closed_at.is_(None),
            Poll.closes_at <= now,
            Poll.closes_at > now - RECENT,
        )
    ).all()
    for poll in polls:
        notify(
            db,
            condominium_user_ids(db, poll.condominium_id) - _already(db, Kind.POLL_CLOSED, "pollId", poll.id),
            poll.building_id,
            Kind.POLL_CLOSED,
            {"pollId": str(poll.id), "question": poll.question},
        )
    db.commit()


def meetings_soon(db: DbSession, now: datetime | None = None) -> None:
    """30 to 60 minutes before a meeting starts, unless it was scheduled only minutes ago."""
    now = now or utcnow()
    if not db.scalar(text("SELECT pg_try_advisory_xact_lock(80451292)")):
        db.rollback()
        return
    meetings = db.scalars(
        select(Meeting)
        .join(Building, Building.id == Meeting.building_id)
        .where(
            Building.deleted_at.is_(None),
            Meeting.cancelled_at.is_(None),
            Meeting.starts_at > now,
            Meeting.starts_at <= now + MEETING_LEAD,
            # The invitation itself was the reminder.
            Meeting.created_at <= now - timedelta(minutes=15),
        )
    ).all()
    for meeting in meetings:
        notify(
            db,
            condominium_user_ids(db, meeting.condominium_id)
            - _already(db, Kind.MEETING_SOON, "meetingId", meeting.id),
            meeting.building_id,
            Kind.MEETING_SOON,
            {
                "meetingId": str(meeting.id),
                "kind": meeting.kind.value,
                "startsAt": meeting.starts_at.isoformat(),
                "place": meeting.place,
                "online": meeting.format.value != "IN_PERSON",
            },
        )
    db.commit()


def run_once() -> None:
    with get_session_factory()() as db:
        poll_deadlines(db)
    with get_session_factory()() as db:
        poll_results(db)
    with get_session_factory()() as db:
        meetings_soon(db)
    from app.finance import reminders as fees  # finance imports notifications; import late

    with get_session_factory()() as db:
        fees.automatic(db)


async def run_reminders() -> None:
    while True:
        try:
            await asyncio.to_thread(run_once)
        except Exception:
            logger.exception("Scheduled notifications failed")
        await asyncio.sleep(INTERVAL_SECONDS)
