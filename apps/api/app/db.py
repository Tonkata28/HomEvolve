"""Database connection and the base class for all tables.

Each request gets its own session (see `get_db`); services commit when their work is done.
"""

from collections.abc import Iterator
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

SOFIA = ZoneInfo("Europe/Sofia")


class Base(DeclarativeBase):
    """Parent of every table class."""


def utcnow() -> datetime:
    """Current time in UTC without a time zone, the way the columns store it (timestamp(3))."""
    return datetime.now(UTC).replace(tzinfo=None)


def local_today() -> date:
    """Today's date in Bulgaria. Months and due dates follow the local calendar, not UTC: between
    00:00 and 02:00 (03:00 in summer) on the 1st, UTC is still in the previous month."""
    return datetime.now(SOFIA).date()


_engine = None
_session_factory: sessionmaker[Session] | None = None


def get_session_factory() -> sessionmaker[Session]:
    """Creates the connection pool on first use, so importing the app needs no database."""
    global _engine, _session_factory
    if _session_factory is None:
        # pool_pre_ping: a free database plan closes idle connections; check before reuse.
        _engine = create_engine(get_settings().database_url, pool_pre_ping=True)
        _session_factory = sessionmaker(bind=_engine, expire_on_commit=False)
    return _session_factory


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request, always closed afterwards."""
    db = get_session_factory()()
    try:
        yield db
    finally:
        db.close()
