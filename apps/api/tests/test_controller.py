"""What the controller may do (ЗУЕС чл. 7, ал. 4; чл. 12, ал. 1; чл. 24, ал. 4-5)."""

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select, text

from tests.test_cash import b  # noqa: F401


def _make_controller(client, b):  # noqa: F811
    choices = client.get(f"/api/condominiums/{b['condo']}/controller", headers=b["manager"]).json()
    petar = next(c for c in choices["candidates"] if c["name"] == "Петър Николов")
    client.put(
        f"/api/condominiums/{b['condo']}/controller",
        headers=b["manager"],
        json={"personId": petar["personId"]},
    )


def test_the_controller_reads_the_register_and_the_history_but_owners_do_not(client, b):  # noqa: F811
    url = f"/api/buildings/{b['building']}/register"
    assert client.get(url, headers=b["controller"]).status_code == 403
    _make_controller(client, b)
    assert len(client.get(url, headers=b["controller"]).json()["units"]) == 6
    assert client.get(f"/api/buildings/{b['building']}/history", headers=b["controller"]).status_code == 200
    assert client.get(url, headers=b["owner"]).status_code == 403


def test_the_controller_can_convene_a_general_meeting(client, b):  # noqa: F811
    _make_controller(client, b)
    body = {
        "kind": "GENERAL",
        "startsAt": (datetime.now(UTC) + timedelta(days=10)).isoformat(),
        "place": "Фоайе",
        "format": "IN_PERSON",
        "agenda": ["Отчет за касата"],
    }
    url = f"/api/buildings/{b['building']}/meetings"
    assert client.post(url, headers=b["controller"], json=body).status_code == 201
    assert client.post(url, headers=b["owner"], json=body).status_code == 404


def test_cash_check_by_the_controller_is_seen_by_everyone_and_never_changes(client, db, b):  # noqa: F811
    url = f"/api/condominiums/{b['condo']}/cash-checks"
    check = {"checkedOn": date.today().isoformat(), "countedCents": 0, "result": "OK"}
    assert client.post(url, headers=b["controller"], json=check).status_code == 403  # not yet controller
    _make_controller(client, b)
    assert client.post(url, headers=b["manager"], json=check).status_code == 403  # nobody checks themself
    wrong = {**check, "countedCents": 500, "result": "VIOLATION"}
    assert client.post(url, headers=b["controller"], json=wrong).status_code == 400  # findings needed
    saved = client.post(
        url, headers=b["controller"], json={**wrong, "findings": "В касата има 5 € без разписка."}
    ).json()
    assert saved["differenceCents"] == 500 and saved["authorName"] == "Петър Николов"
    seen = client.get(url, headers=b["owner"]).json()
    assert seen["checks"][0]["result"] == "VIOLATION" and seen["canCheck"] is False
    with pytest.raises(Exception, match="append-only"):
        db.execute(text("DELETE FROM cash_checks"))
    db.rollback()


@pytest.mark.parametrize(
    ("instant", "local_day"),
    [
        ("2026-11-28T22:30:00+00:00", "2026-11-29"),
        ("2026-06-30T21:30:00+00:00", "2026-07-01"),
        ("2026-12-31T22:30:00+00:00", "2027-01-01"),
        ("2026-11-28T21:30:00+00:00", "2026-11-28"),
    ],
)
def test_cash_check_uses_sofia_day_instead_of_server_timezone(client, b, monkeypatch, instant, local_day):  # noqa: F811
    from app.cash import checks
    from app.db import SOFIA

    _make_controller(client, b)
    monkeypatch.setattr(
        checks, "local_today", lambda: datetime.fromisoformat(instant).astimezone(SOFIA).date()
    )
    url = f"/api/condominiums/{b['condo']}/cash-checks"
    body = {"checkedOn": local_day, "countedCents": 0, "result": "OK"}
    response = client.post(url, headers=b["controller"], json=body)
    assert response.status_code == 201
    assert response.json()["checkedOn"] == local_day
    tomorrow = date.fromisoformat(local_day) + timedelta(days=1)
    response = client.post(url, headers=b["controller"], json={**body, "checkedOn": tomorrow.isoformat()})
    assert response.status_code == 400


def test_a_controller_who_checked_the_cash_can_delete_their_account(client, db, b):  # noqa: F811
    from app.auth.erasure import erase
    from app.auth.models import User

    _make_controller(client, b)
    url = f"/api/condominiums/{b['condo']}/cash-checks"
    check = {"checkedOn": date.today().isoformat(), "countedCents": 0, "result": "OK"}
    assert client.post(url, headers=b["controller"], json=check).status_code == 201
    row = db.execute(text("SELECT * FROM cash_checks")).mappings().one()
    # Anything but clearing the author is still refused, the author included.
    for change in (
        "UPDATE cash_checks SET counted_cents = 1",
        "UPDATE cash_checks SET author_name = 'Друг'",
        "UPDATE cash_checks SET author_id = NULL, result = 'VIOLATION'",
        "UPDATE cash_checks SET author_id = (SELECT id FROM users WHERE id <> cash_checks.author_id LIMIT 1)",
    ):
        with pytest.raises(Exception, match="append-only"):
            db.execute(text(change))
        db.rollback()

    erase(db, db.scalar(select(User).where(User.id == row["author_id"])))
    db.commit()
    after = db.execute(text("SELECT * FROM cash_checks")).mappings().one()
    assert after["author_id"] is None
    assert {**after, "author_id": row["author_id"]} == dict(row)  # the check itself is untouched
    with pytest.raises(Exception, match="append-only"):
        db.execute(text("DELETE FROM cash_checks"))
    db.rollback()
