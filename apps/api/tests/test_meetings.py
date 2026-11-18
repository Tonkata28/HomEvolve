"""Meetings and the protocol assistant against the real PostgreSQL test database (MEET01–09, AT06, AT07)."""

import io
from datetime import UTC, datetime, timedelta

import pytest
from docx import Document

from app.auth import sessions
from app.buildings.models import ManagementMode
from app.buildings.setup import find_unit
from app.chat.models import Message, MessageKind
from app.meetings.models import Meeting
from app.seed import create_building, demo_user, make_manager, make_owner, three_per_floor


def bearer(db, user):
    return {"Authorization": "Bearer " + sessions.create_session(db, user, None).access_token}


@pytest.fixture
def b(db):
    condos = create_building(
        db,
        name="Събрания",
        address="ул. Събрание 3",
        city="Пловдив",
        mode=ManagementMode.TOGETHER,
        entrances={"А": three_per_floor(6)},
        codes={"*": "MEETTST1"},
    )
    maria = demo_user(db, "maria.meet@example.com", "Мария Иванова")
    georgi = demo_user(db, "georgi.meet@example.com", "Георги Петров")
    stranger = demo_user(db, "stranger.meet@example.com", "Външен")
    make_manager(db, maria, condos["А"])
    make_owner(db, georgi, find_unit(db, condos["А"], "А", "2"))
    db.commit()
    return {
        "building": str(condos["А"].building_id),
        "manager": bearer(db, maria),
        "owner": bearer(db, georgi),
        "stranger": bearer(db, stranger),
    }


def plan(client, b, **changes):
    body = {
        "kind": "GENERAL",
        "startsAt": (datetime.now(UTC) + timedelta(days=5)).isoformat(),
        "place": "Фоайе, вход А",
        "format": "IN_PERSON",
        "chair": "Мария Иванова",
        "agenda": ["Ремонт на покрива", "Бюджет за 2027 г.", "Видеонаблюдение"],
        **changes,
    }
    return client.post(f"/api/buildings/{b['building']}/meetings", headers=b["manager"], json=body)


def answers(meeting, **overrides):
    roof, budget, cameras = (item["id"] for item in meeting["agenda"])
    body = {
        "chair": "Мария Иванова",
        "secretary": "Георги Петров",
        "present": 12,
        "representedUnits": 5,
        "proxies": True,
        "proxiesCount": 2,
        "items": [
            {
                "agendaItemId": roof,
                "discussed": True,
                "summary": "Оферти от три фирми",
                "proposal": "Ремонт с фирма „Покрив“ до 30.04.2027",
                "voted": True,
                "votesFor": 4,
                "votesAgainst": 1,
                "votesAbstain": 0,
                "result": "ACCEPTED",
                "followUp": "Управителят сключва договор",
            },
            {
                "agendaItemId": budget,
                "discussed": True,
                "summary": "Обсъден проектобюджетът",
                "result": "NO_DECISION",
            },
            {"agendaItemId": cameras, "discussed": False, "result": "POSTPONED"},
        ],
    }
    return body | overrides


def to_past(db, meeting_id):
    row = db.get(Meeting, meeting_id)
    row.starts_at = row.starts_at - timedelta(days=10)
    db.commit()


def test_a_meeting_is_planned_announced_and_seen(client, db, b):
    assert plan(client, b, format="ONLINE").status_code == 400  # online needs a link
    assert plan(client, b, startsAt=(datetime.now(UTC) - timedelta(hours=1)).isoformat()).status_code == 400
    assert client.post(
        f"/api/buildings/{b['building']}/meetings",
        headers=b["owner"],
        json={
            "kind": "GENERAL",
            "startsAt": "2030-01-01T10:00:00Z",
            "place": "Фоайе",
            "format": "IN_PERSON",
            "agenda": ["Т"],
        },
    ).status_code in (400, 404)
    meeting = plan(client, b).json()
    assert [a["title"] for a in meeting["agenda"]] == [
        "Ремонт на покрива",
        "Бюджет за 2027 г.",
        "Видеонаблюдение",
    ]
    # The building chat gets an announcement from the management (NOT02).
    announcement = db.query(Message).filter(Message.kind == MessageKind.ANNOUNCEMENT).one()
    assert "общо събрание" in announcement.text
    seen = client.get(f"/api/buildings/{b['building']}/meetings", headers=b["owner"]).json()
    assert len(seen) == 1 and seen[0]["canIntend"] and not seen[0]["canManage"]
    assert client.get(f"/api/buildings/{b['building']}/meetings", headers=b["stranger"]).status_code == 404
    going = client.put(
        f"/api/meetings/{meeting['id']}/intention", headers=b["owner"], json={"going": True}
    ).json()
    assert going["myIntention"] is True and going["going"] == 1
    invitation = client.get(f"/api/meetings/{meeting['id']}/invitation.pdf", headers=b["owner"])
    assert invitation.status_code == 200 and invitation.content.startswith(b"%PDF")


def test_the_assistant_never_invents_a_decision(client, b):
    """AT06 / MEET04: no vote means no decision; a discussion has no votes at all."""
    meeting = plan(client, b).json()
    url = f"/api/meetings/{meeting['id']}/protocol"
    good = answers(meeting)
    roof = good["items"][0]
    for broken in (
        {**roof, "voted": False, "result": "ACCEPTED"},  # a result without a vote
        {**roof, "proposal": None},  # a vote without a proposal
        {**roof, "votesFor": None},  # a vote without numbers
    ):
        body = {**good, "items": [broken, *good["items"][1:]]}
        assert client.put(url, headers=b["manager"], json=body).status_code == 400
    assert client.put(url, headers=b["manager"], json={**good, "items": good["items"][:2]}).status_code == 400

    discussion = plan(client, b, kind="DISCUSSION").json()
    talk = answers(discussion)
    assert (
        client.put(f"/api/meetings/{discussion['id']}/protocol", headers=b["manager"], json=talk).status_code
        == 400
    )
    talk["items"][0] |= {
        "voted": False,
        "votesFor": None,
        "votesAgainst": None,
        "votesAbstain": None,
        "result": "NO_DECISION",
    }
    assert (
        client.put(f"/api/meetings/{discussion['id']}/protocol", headers=b["manager"], json=talk).status_code
        == 200
    )
    text = "\n".join(
        p.text
        for p in Document(
            io.BytesIO(
                client.get(f"/api/meetings/{discussion['id']}/protocol.docx", headers=b["manager"]).content
            )
        ).paragraphs
    )
    assert "не е общо събрание по смисъла на ЗУЕС" in text
    assert "Решението е прието" not in text and "Гласуване" not in text


def test_protocol_draft_document_and_publication(client, db, b):
    """AT07: the DOCX opens in Word and holds exactly the confirmed answers.

    Residents see the protocol only once it is published (MEET09).
    """
    meeting = plan(client, b).json()
    url = f"/api/meetings/{meeting['id']}/protocol"
    saved = client.put(url, headers=b["manager"], json=answers(meeting)).json()
    assert saved["info"]["status"] == "DRAFT" and saved["info"]["version"] == 1
    assert (
        client.put(url, headers=b["manager"], json=answers(meeting, present=13)).json()["info"]["version"]
        == 2
    )
    # A draft is not for the residents (MEET09).
    assert client.get(url, headers=b["owner"]).status_code == 404
    assert client.get(f"{url}.pdf", headers=b["owner"]).status_code == 404
    listed = client.get(f"/api/buildings/{b['building']}/meetings", headers=b["owner"]).json()[0]
    assert listed["protocol"] is None and listed["decisions"] == []

    docx = client.get(f"{url}.docx", headers=b["manager"])
    text = "\n".join(p.text for p in Document(io.BytesIO(docx.content)).paragraphs)
    assert "Председател: Мария Иванова" in text and "Протоколчик: Георги Петров" in text
    assert "Присъстват 13 лица, които представляват 5 от общо 6 самостоятелни обекта." in text
    assert "„за“ 4, „против“ 1, „въздържали се“ 0" in text and "Решението е прието." in text
    assert "Точката е обсъдена без гласуване и без решение." in text
    assert "Точката е отложена." in text
    assert "Проект: не е публикуван." in text
    assert client.get(f"{url}.pdf", headers=b["manager"]).content.startswith(b"%PDF")

    assert client.post(f"{url}/publish", headers=b["manager"]).status_code == 409  # not before the meeting
    to_past(db, meeting["id"])
    assert client.post(f"{url}/publish", headers=b["manager"]).json()["info"]["status"] == "PUBLISHED"
    assert (
        client.put(url, headers=b["manager"], json=answers(meeting)).status_code == 409
    )  # published stays as it is
    resident = client.get(f"/api/buildings/{b['building']}/meetings", headers=b["owner"]).json()[0]
    assert [(d["title"], d["result"]) for d in resident["decisions"]] == [
        ("Ремонт на покрива", "ACCEPTED"),
        ("Бюджет за 2027 г.", "NO_DECISION"),
    ]
    assert client.get(f"{url}.pdf", headers=b["owner"]).status_code == 200
