"""One reminder during a poll's final 24 hours, even when nobody has the app open."""

import asyncio
import logging
from datetime import datetime, timedelta

from sqlalchemy import select, text
from sqlalchemy.orm import Session as DbSession

from app.buildings.models import Building
from app.community.models import Poll
from app.db import get_session_factory, utcnow
from app.notifications.models import Notification
from app.notifications.service import Kind, condominium_user_ids, notify

logger = logging.getLogger("homevolve.reminders")
INTERVAL_SECONDS = 60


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


def run_once() -> None:
    with get_session_factory()() as db:
        poll_deadlines(db)


async def run_reminders() -> None:
    while True:
        try:
            await asyncio.to_thread(run_once)
        except Exception:
            logger.exception("Poll deadline reminders failed")
        await asyncio.sleep(INTERVAL_SECONDS)
