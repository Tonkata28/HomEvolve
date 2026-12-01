from datetime import UTC, date, datetime

from app import db as app_db
from app.finance.charges import this_month


def test_the_month_turns_at_midnight_in_bulgaria_not_in_utc(monkeypatch):
    # 1 December, 00:30 in Sofia = 30 November, 22:30 UTC.
    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 11, 30, 22, 30, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr(app_db, "datetime", Frozen)
    assert app_db.local_today() == date(2026, 12, 1)
    assert this_month() == date(2026, 12, 1)
