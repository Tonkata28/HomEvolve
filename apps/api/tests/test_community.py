"""Signals (ISSUE01–ISSUE04) and polls against the real PostgreSQL test database."""

from datetime import timedelta

import pytest

from app.auth import sessions
from app.buildings.models import ManagementMode
from app.buildings.setup import find_unit
from app.community.models import Poll
from app.db import utcnow
from app.seed import create_building, demo_user, make_manager, make_owner, make_tenant, three_per_floor


def bearer(db, user):
    return {"Authorization": "Bearer " + sessions.create_session(db, user, None).access_token}


@pytest.fixture
def b(db):
    """Two entrances managed separately: Мария manages А, Иван manages Б.
    Георги owns ап. 2 and ап. 3 in А, Петър owns ап. 4 in А, Елена rents ап. 5 in А."""
    condos = create_building(
        db,
        name="Общност",
        address="ул. Общност 1",
        city="София",
        mode=ManagementMode.SEPARATE,
        entrances={"А": three_per_floor(6), "Б": three_per_floor(6)},
        codes={"А": "COMMTSTA", "Б": "COMMTSTB"},
    )
    people = {
        "maria": demo_user(db, "maria.comm@example.com", "Мария Иванова"),
        "ivan": demo_user(db, "ivan.comm@example.com", "Иван Димитров"),
        "georgi": demo_user(db, "georgi.comm@example.com", "Георги Петров"),
        "petar": demo_user(db, "petar.comm@example.com", "Петър Николов"),
        "elena": demo_user(db, "elena.comm@example.com", "Елена Стоянова"),
        "stranger": demo_user(db, "stranger.comm@example.com", "Външен Човек"),
    }
    make_manager(db, people["maria"], condos["А"])
    make_manager(db, people["ivan"], condos["Б"])
    make_owner(db, people["georgi"], find_unit(db, condos["А"], "А", "2"))
    make_owner(db, people["georgi"], find_unit(db, condos["А"], "А", "3"))
    make_owner(db, people["petar"], find_unit(db, condos["А"], "А", "4"))
    make_tenant(db, people["elena"], find_unit(db, condos["А"], "А", "5"))
    db.commit()
    data = {name: bearer(db, user) for name, user in people.items()}
    data["building"] = str(condos["А"].building_id)
    data["condo_a"] = str(condos["А"].id)
    return data


def report(client, b, who="georgi", **changes):
    body = {
        "title": "Осветление в коридора",
        "description": "Не работи от вчера",
        "entrance": "А",
        "floor": 2,
        **changes,
    }
    return client.post(f"/api/buildings/{b['building']}/issues", headers=b[who], json=body)


def test_a_signal_goes_from_new_to_resolved(client, b):
    created = report(client, b)
    assert created.status_code == 201 and created.json()["status"] == "NEW"
    sid = created.json()["id"]
    assert report(client, b, "stranger").status_code == 404
    listed = client.get(f"/api/buildings/{b['building']}/issues", headers=b["elena"]).json()
    assert [(i["title"], i["canConfirm"], i["canManage"]) for i in listed] == [
        ("Осветление в коридора", True, False)
    ]
    # Others confirm it; the author cannot.
    assert client.put(f"/api/issues/{sid}/confirmation", headers=b["elena"]).json()["confirmations"] == 1
    assert client.put(f"/api/issues/{sid}/confirmation", headers=b["petar"]).json()["confirmations"] == 2
    assert client.put(f"/api/issues/{sid}/confirmation", headers=b["georgi"]).status_code == 409
    # Only the manager of entrance А moves it on; the manager of Б cannot.
    body = {"status": "IN_PROGRESS", "note": "Очаква се електротехник"}
    assert client.post(f"/api/issues/{sid}/status", headers=b["ivan"], json=body).status_code == 403
    assert client.post(f"/api/issues/{sid}/status", headers=b["petar"], json=body).status_code == 403
    working = client.post(f"/api/issues/{sid}/status", headers=b["maria"], json=body).json()
    assert working["status"] == "IN_PROGRESS" and working["lastUpdate"] == "Очаква се електротехник"
    done = client.post(f"/api/issues/{sid}/status", headers=b["maria"], json={"status": "RESOLVED"}).json()
    assert [e["kind"] for e in done["history"]] == ["CREATED", "STATUS", "STATUS"]
    closed = client.get(f"/api/buildings/{b['building']}/issues?closed=true", headers=b["elena"]).json()
    assert [i["status"] for i in closed] == ["RESOLVED"]
    assert client.get(f"/api/buildings/{b['building']}/issues", headers=b["elena"]).json() == []


def test_withdrawal_needs_a_reason_and_the_manager(client, b):
    """ISSUE02–ISSUE04."""
    sid = report(client, b).json()["id"]
    url = f"/api/issues/{sid}/withdrawals"
    assert (
        client.post(url, headers=b["georgi"], json={"reason": "  кратко  "}).status_code == 400
    )  # 6 characters
    assert client.post(url, headers=b["georgi"], json={"reason": "123456789"}).status_code == 400  # 9
    assert (
        client.post(url, headers=b["petar"], json={"reason": "Не е мой сигнал, но искам"}).status_code == 403
    )
    asked = client.post(url, headers=b["georgi"], json={"reason": "1234567890"})  # exactly 10
    assert asked.status_code == 201
    assert asked.json()["withdrawal"] == "PENDING" and not asked.json()["canWithdraw"]
    assert asked.json()["status"] == "NEW"  # the signal stays active while waiting
    assert client.post(url, headers=b["georgi"], json={"reason": "Още веднъж, моля"}).status_code == 409

    pending = client.get(f"/api/buildings/{b['building']}/withdrawals", headers=b["maria"]).json()
    assert [(w["requesterName"], w["reason"]) for w in pending] == [("Георги Петров", "1234567890")]
    assert client.get(f"/api/buildings/{b['building']}/withdrawals", headers=b["ivan"]).json() == []
    rid = pending[0]["id"]
    assert client.post(f"/api/withdrawals/{rid}/reject", headers=b["maria"]).json()["status"] == "REJECTED"
    assert (
        client.post(f"/api/withdrawals/{rid}/approve", headers=b["maria"]).status_code == 409
    )  # already decided
    after = client.get(f"/api/issues/{sid}", headers=b["georgi"]).json()
    assert after["status"] == "NEW" and after["canWithdraw"] and after["withdrawal"] == "REJECTED"

    # A second request after a rejection is allowed, and an approval closes the signal as withdrawn.
    client.post(url, headers=b["georgi"], json={"reason": "Подадох го за грешен вход"})
    rid = client.get(f"/api/buildings/{b['building']}/withdrawals", headers=b["maria"]).json()[0]["id"]
    assert client.post(f"/api/withdrawals/{rid}/approve", headers=b["maria"]).json()["status"] == "APPROVED"
    final = client.get(f"/api/issues/{sid}", headers=b["georgi"]).json()
    assert final["status"] == "WITHDRAWN"
    assert [e["kind"] for e in final["history"]] == [
        "CREATED",
        "WITHDRAWAL_REQUESTED",
        "WITHDRAWAL_REJECTED",
        "WITHDRAWAL_REQUESTED",
        "WITHDRAWAL_APPROVED",
    ]


def test_polls_count_one_vote_per_apartment(client, db, b):
    url = f"/api/buildings/{b['building']}/polls"
    body = {"question": "Да обновим ли осветлението?", "options": ["Да", "Не"], "days": 7}
    assert client.post(url, headers=b["georgi"], json=body).status_code == 404  # only a manager
    assert client.post(url, headers=b["maria"], json={**body, "options": ["Да", "да"]}).status_code == 400
    poll = client.post(url, headers=b["maria"], json=body).json()
    assert poll["totalUnits"] == 6 and poll["votedUnits"] == 0
    yes, no = (o["id"] for o in poll["options"])

    seen = client.get(url, headers=b["petar"]).json()[0]
    assert seen["canVote"] and seen["options"][0]["votes"] is None  # results hidden before voting
    assert client.get(url, headers=b["ivan"]).json() == []  # entrance Б does not see entrance А's poll
    tenant = client.post(f"/api/polls/{poll['id']}/vote", headers=b["elena"], json={"optionId": yes})
    assert tenant.status_code == 403  # owners vote

    # Георги owns two apartments: his vote counts for both.
    georgi = client.post(f"/api/polls/{poll['id']}/vote", headers=b["georgi"], json={"optionId": yes}).json()
    assert georgi["votedUnits"] == 2 and georgi["myOptionId"] == yes and georgi["options"][0]["votes"] == 2
    changed = client.post(f"/api/polls/{poll['id']}/vote", headers=b["georgi"], json={"optionId": no}).json()
    assert changed["votedUnits"] == 2 and changed["options"][1]["votes"] == 2
    client.post(f"/api/polls/{poll['id']}/vote", headers=b["petar"], json={"optionId": yes})

    # After the deadline nobody votes, and everyone sees the result.
    row = db.get(Poll, poll["id"])
    row.closes_at = utcnow() - timedelta(minutes=1)
    db.commit()
    assert (
        client.post(f"/api/polls/{poll['id']}/vote", headers=b["petar"], json={"optionId": no}).status_code
        == 409
    )
    result = client.get(url, headers=b["elena"]).json()[0]
    assert result["closed"] and [o["votes"] for o in result["options"]] == [1, 2]


def test_manager_can_close_a_poll_early(client, b):
    url = f"/api/buildings/{b['building']}/polls"
    poll = client.post(
        url,
        headers=b["maria"],
        json={"question": "Нов цвят на входа?", "options": ["Бял", "Син"], "days": 10},
    ).json()
    assert client.post(f"/api/polls/{poll['id']}/close", headers=b["georgi"]).status_code == 404
    assert client.post(f"/api/polls/{poll['id']}/close", headers=b["maria"]).json()["closed"]


def test_manager_summary_announcements_and_moderation(client, b):
    report(client, b)
    url = f"/api/buildings/{b['building']}/community/summary"
    assert client.get(url, headers=b["georgi"]).status_code == 404
    summary = client.get(url, headers=b["maria"]).json()
    assert summary["newIssues"] == 1 and summary["withdrawals"] == 0 and summary["buildingChatMembers"] == 5

    # An announcement goes to the building chat, highlighted (NOT02); residents cannot post one.
    body = {"text": "Утре от 9 до 12 ч. няма да има вода."}
    assert (
        client.post(
            f"/api/buildings/{b['building']}/announcements", headers=b["georgi"], json=body
        ).status_code
        == 404
    )
    sent = client.post(f"/api/buildings/{b['building']}/announcements", headers=b["maria"], json=body).json()
    assert sent["kind"] == "ANNOUNCEMENT"

    # Moderation: the manager hides a message in the building chat; it stays, but shows as hidden.
    chat = summary["buildingChatId"]
    bad = client.post(
        f"/api/chat/conversations/{chat}/messages",
        headers=b["petar"],
        json={"clientId": "00000000-0000-4000-8000-000000000001", "text": "Неуместно съобщение"},
    ).json()
    assert client.post(f"/api/chat/messages/{bad['id']}/hide", headers=b["georgi"]).status_code == 404
    hidden = client.post(f"/api/chat/messages/{bad['id']}/hide", headers=b["maria"]).json()
    assert hidden["hidden"] and hidden["text"] == ""
    seen = client.get(f"/api/chat/conversations/{chat}/messages", headers=b["elena"]).json()
    assert [(m["hidden"], m["text"]) for m in seen][-1] == (True, "")
    assert client.get(f"/api/chat/conversations/{chat}", headers=b["maria"]).json()["canModerate"]
    assert not client.get(f"/api/chat/conversations/{chat}", headers=b["georgi"]).json()["canModerate"]
