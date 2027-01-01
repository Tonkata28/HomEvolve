"""„Годишен отчет“: the year's numbers add up, and only members of the condominium get the PDF."""

import uuid
from datetime import timedelta

from sqlalchemy import select

from app.finance.annual import euro, year_of
from app.finance.charges import this_month
from app.finance.models import Payment
from tests.test_cash import b, expense, take_cash, upload  # noqa: F401


def test_the_year_adds_up(client, db, b):  # noqa: F811
    take_cash(client, b)
    doc = upload(client, b).json()["id"]
    assert expense(client, b, documentId=doc, amountCents=800, paidFrom="CASH").status_code == 201
    reversed_one = expense(client, b, documentId=doc, amountCents=100, confirmDuplicate=True).json()
    client.post(
        "/api/cash/reversals",
        headers=b["manager"],
        json={"expenseId": reversed_one["id"], "reason": "Грешка"},
    )
    condo, year = uuid.UUID(b["condo"]), this_month().year
    now = year_of(db, condo, year)
    assert (now.opening, now.received, now.spent, now.closing) == (0, 1300, 800, 500)
    assert (now.charged, now.collected) == (6 * 1300, 1300)
    assert now.by_month[this_month().month] == [6 * 1300, 1300]
    after = year_of(db, condo, year + 1)
    assert (after.opening, after.received, after.spent, after.closing) == (500, 0, 0, 500)
    before = year_of(db, condo, year - 1)
    assert (before.opening, before.received, before.closing) == (0, 0, 0)


def test_new_year_night_counts_by_the_bulgarian_calendar(client, db, b):  # noqa: F811
    take_cash(client, b)
    payment = db.scalar(select(Payment))
    year = this_month().year
    # 22:30 UTC on 31 December is 00:30 on 1 January in Sofia.
    payment.confirmed_at = payment.confirmed_at.replace(year=year - 1, month=12, day=31, hour=22, minute=30)
    db.commit()
    assert year_of(db, uuid.UUID(b["condo"]), year).received == 1300
    payment.confirmed_at -= timedelta(hours=2)
    db.commit()
    assert year_of(db, uuid.UUID(b["condo"]), year).opening == 1300


def test_members_download_the_pdf_and_strangers_do_not(client, db, b):  # noqa: F811
    take_cash(client, b)
    doc = upload(client, b).json()["id"]
    expense(client, b, documentId=doc)
    base = f"/api/buildings/{b['building']}/finance/annual.pdf?condominiumId={b['condo']}&year="
    url = f"{base}{this_month().year}"
    for who in ("manager", "owner", "tenant"):
        got = client.get(url, headers=b[who])
        assert got.status_code == 200 and got.content.startswith(b"%PDF")
        assert got.headers["content-type"] == "application/pdf"
    from app.seed import demo_user
    from tests.test_cash import bearer

    stranger = demo_user(db, "stranger.annual@example.com", "Чужд Човек")
    db.commit()
    assert client.get(url, headers=bearer(db, stranger)).status_code == 404
    assert client.get(url).status_code == 401
    # A year with nothing in it is still a readable page.
    empty = client.get(f"{base}2001", headers=b["owner"])
    assert empty.status_code == 200 and empty.content.startswith(b"%PDF")


def test_amounts_read_like_bulgarian_money():
    assert euro(123456789) == "1 234 567,89 €"
    assert euro(-5) == "−0,05 €"
