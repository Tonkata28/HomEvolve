"""Every update someone else makes reaches the bell (and so push): signals, polls, meetings,
the cash book, the controller, fee rules, documents, offers and new chat groups."""

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select

from app.community.models import Poll
from app.finance.charges import this_month
from app.meetings.models import Meeting
from app.notifications.reminders import INTERVAL_SECONDS, MEETING_LEAD, meetings_soon, poll_results


def kinds(client, headers):
    return [n["kind"] for n in client.get("/api/notifications", headers=headers).json()["items"]]


def latest(client, headers):
    return client.get("/api/notifications", headers=headers).json()["items"][0]


# --- Signals and polls ---------------------------------------------------------------------------------

from tests.test_community import b as community  # noqa: E402, F401
from tests.test_community import report  # noqa: E402


@pytest.fixture
def c(community):  # noqa: F811
    return community


def test_a_note_and_a_confirmation_reach_the_author_and_a_withdrawal_reaches_the_manager(client, c):
    sid = report(client, c).json()["id"]
    client.post("/api/notifications/read-all", headers=c["maria"])
    assert client.put(f"/api/issues/{sid}/confirmation", headers=c["petar"]).status_code == 200
    assert client.delete(f"/api/issues/{sid}/confirmation", headers=c["petar"]).status_code in (200, 204)
    assert client.put(f"/api/issues/{sid}/confirmation", headers=c["petar"]).status_code == 200
    assert kinds(client, c["georgi"]).count("ISSUE_CONFIRMED") == 1  # once per neighbour, not per click
    assert kinds(client, c["petar"]) == []

    note = client.post(f"/api/issues/{sid}/notes", headers=c["maria"], json={"text": "Подменена крушка"})
    assert note.status_code == 200
    seen = latest(client, c["georgi"])
    assert seen["kind"] == "ISSUE_NOTE" and seen["params"]["note"] == "Подменена крушка"

    asked = client.post(
        f"/api/issues/{sid}/withdrawals", headers=c["georgi"], json={"reason": "Вече работи отново"}
    )
    assert asked.status_code == 201
    told = latest(client, c["maria"])
    assert told["kind"] == "WITHDRAWAL_REQUESTED" and told["params"]["reason"] == "Вече работи отново"
    assert "WITHDRAWAL_REQUESTED" not in kinds(client, c["ivan"])  # the other entrance's manager


def poll_body(c):
    return {
        "question": "Да боядисаме ли входа?",
        "options": ["Да", "Не"],
        "days": 7,
        "condominiumId": c["condo_a"],
    }


def test_closing_a_poll_tells_everyone_once_and_the_deadline_job_does_not_repeat_it(client, c, db):
    poll = client.post(f"/api/buildings/{c['building']}/polls", headers=c["maria"], json=poll_body(c)).json()
    assert client.post(f"/api/polls/{poll['id']}/close", headers=c["maria"]).status_code == 200
    assert kinds(client, c["georgi"]).count("POLL_CLOSED") == 1
    assert "POLL_CLOSED" not in kinds(client, c["maria"])  # she closed it
    poll_results(db, datetime.now(UTC) + timedelta(days=8))
    assert kinds(client, c["georgi"]).count("POLL_CLOSED") == 1


def test_a_poll_that_runs_out_announces_its_results_once(client, c, db):
    client.post(f"/api/buildings/{c['building']}/polls", headers=c["maria"], json=poll_body(c))
    item = db.scalar(select(Poll))
    deadline = item.closes_at
    poll_results(db, deadline - timedelta(minutes=1))
    assert "POLL_CLOSED" not in kinds(client, c["georgi"])  # still open
    poll_results(db, deadline + timedelta(minutes=1))
    poll_results(db, deadline + timedelta(minutes=2))
    assert kinds(client, c["georgi"]).count("POLL_CLOSED") == 1
    assert kinds(client, c["maria"]).count("POLL_CLOSED") == 1  # nobody closed it by hand
    poll_results(db, deadline + timedelta(days=1))  # long past: old polls stay quiet
    assert kinds(client, c["elena"]).count("POLL_CLOSED") == 1


# --- Meetings ------------------------------------------------------------------------------------------

from tests.test_meeting_rooms import START, clock, meeting, url, video_config  # noqa: E402, F401
from tests.test_meetings import b as meetings_building  # noqa: E402, F401


@pytest.fixture
def b(meetings_building):  # noqa: F811
    return meetings_building


def test_an_hour_before_the_meeting_and_when_it_starts(client, b, db, meeting, video_config, monkeypatch):  # noqa: F811
    row = db.get(Meeting, __import__("uuid").UUID(meeting["id"]))
    row.created_at = START - timedelta(days=1)
    db.commit()
    meetings_soon(db, START - timedelta(hours=2))
    assert "MEETING_SOON" not in kinds(client, b["owner"])  # too early
    meetings_soon(db, START - timedelta(minutes=50))
    meetings_soon(db, START - timedelta(minutes=10))
    assert kinds(client, b["owner"]).count("MEETING_SOON") == 1
    assert latest(client, b["owner"])["params"]["online"] is True

    clock(monkeypatch, START)
    assert client.post(url(meeting) + "/start", headers=b["manager"]).status_code == 200
    assert client.post(url(meeting) + "/start", headers=b["manager"]).status_code == 200
    assert kinds(client, b["owner"]).count("MEETING_STARTED") == 1
    assert "MEETING_STARTED" not in kinds(client, b["manager"])  # the host


def test_a_meeting_planned_minutes_before_gets_no_extra_reminder(client, b, db, meeting):  # noqa: F811
    row = db.get(Meeting, __import__("uuid").UUID(meeting["id"]))
    row.created_at = START - timedelta(minutes=40)
    db.commit()
    meetings_soon(db, START - timedelta(minutes=30))
    assert "MEETING_SOON" not in kinds(client, b["owner"])


# --- Cash book, controller, fee rules -----------------------------------------------------------------

from tests.test_cash import b as cash_building  # noqa: E402, F401
from tests.test_cash import expense, upload  # noqa: E402
from tests.test_controller import _make_controller  # noqa: E402


@pytest.fixture
def k(cash_building):  # noqa: F811
    return cash_building


def test_expenses_disputes_and_decisions(client, k):
    spent = expense(client, k, documentId=upload(client, k).json()["id"]).json()
    told = latest(client, k["owner"])
    assert told["kind"] == "EXPENSE_ADDED" and told["params"]["amountCents"] == 12000
    assert "EXPENSE_ADDED" in kinds(client, k["tenant"])
    assert "EXPENSE_ADDED" not in kinds(client, k["manager"])

    _make_controller(client, k)
    assert latest(client, k["controller"])["kind"] == "CONTROLLER_APPOINTED"
    client.post(f"/api/expenses/{spent['id']}/disputes", headers=k["owner"], json={"text": "Твърде скъпо"})
    assert latest(client, k["manager"])["kind"] == "EXPENSE_DISPUTED"
    assert latest(client, k["controller"])["kind"] == "EXPENSE_DISPUTED"
    assert "EXPENSE_DISPUTED" not in kinds(client, k["tenant"])

    unchecked = expense(
        client,
        k,
        noDocument=True,
        supplier="Георги Колев · ел. техник",
        documentNo=None,
        eik=None,
        amountCents=15000,
        noDocumentReason="Спешен ремонт",
        craftsmanPhone="0888123456",
    ).json()
    decided = client.post(
        f"/api/expenses/{unchecked['id']}/decision", headers=k["controller"], json={"approve": True}
    )
    assert decided.status_code == 200, decided.text
    told = latest(client, k["manager"])
    assert told["kind"] == "EXPENSE_DECIDED" and told["params"]["approved"] is True


def test_a_cash_check_is_announced_to_everyone(client, k):
    _make_controller(client, k)
    check = {"checkedOn": date.today().isoformat(), "countedCents": 0, "result": "OK"}
    assert (
        client.post(
            f"/api/condominiums/{k['condo']}/cash-checks", headers=k["controller"], json=check
        ).status_code
        == 201
    )
    for who in ("owner", "tenant", "manager"):
        assert latest(client, k[who])["kind"] == "CASH_CHECK"


def test_fee_rules_changing_from_a_later_month_are_announced(client, k):
    month = this_month()
    later = date(month.year + (month.month == 12), month.month % 12 + 1, 1)
    body = {
        "category": "MANAGEMENT",
        "basis": "PER_UNIT",
        "amountCents": 300,
        "decision": "ОС 12.03.2026",
        "starts": later.isoformat(),
    }
    assert (
        client.post(f"/api/condominiums/{k['condo']}/fee-rules", headers=k["manager"], json=body).status_code
        == 201
    )
    told = latest(client, k["owner"])
    assert told["kind"] == "FEE_RULES_CHANGED" and told["params"]["starts"] == later.isoformat()
    assert "FEE_RULES_CHANGED" not in kinds(client, k["manager"])


# --- Documents and offers -----------------------------------------------------------------------------

from tests.test_library import b as library_building  # noqa: E402, F401
from tests.test_library import upload as library_upload  # noqa: E402


@pytest.fixture
def lib(library_building):  # noqa: F811
    return library_building


def test_documents_and_offers_reach_the_entrance(client, lib):
    body = {
        "category": "RULES",
        "title": "Договор за асансьора",
        "documentId": library_upload(client, lib),
    }
    assert (
        client.post(f"/api/condominiums/{lib['a']}/library", headers=lib["maria"], json=body).status_code
        == 201
    )
    assert latest(client, lib["georgi"])["kind"] == "DOCUMENT_ADDED"
    assert kinds(client, lib["ivan"]) == []  # entrance Б

    topic = client.post(
        f"/api/condominiums/{lib['a']}/offer-topics", headers=lib["maria"], json={"title": "Покрив"}
    ).json()
    assert latest(client, lib["georgi"])["kind"] == "OFFER_TOPIC"
    client.post(
        f"/api/offer-topics/{topic['id']}/offers",
        headers=lib["maria"],
        json={"company": "Покриви ООД", "amountCents": 435_000},
    )
    assert latest(client, lib["georgi"])["kind"] == "OFFER_ADDED"
    offer = client.get(f"/api/buildings/{lib['building']}/offers", headers=lib["georgi"]).json()[0]["offers"][
        0
    ]
    client.post(f"/api/offers/{offer['id']}/choose", headers=lib["maria"], json={})
    told = latest(client, lib["georgi"])
    assert told["kind"] == "OFFER_CHOSEN" and told["params"]["company"] == "Покриви ООД"
    assert kinds(client, lib["maria"]) == []


def test_reminder_interval_lets_the_database_sleep_but_misses_no_meeting():
    assert INTERVAL_SECONDS >= 3 * 5 * 60  # Neon pauses after 5 idle minutes
    assert INTERVAL_SECONDS <= MEETING_LEAD.total_seconds() / 2
