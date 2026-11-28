"""The bell (NOT01–02): who gets which notification, settings, and reading them."""

import pytest

from app.auth import sessions
from app.buildings.models import ManagementMode
from app.buildings.setup import find_unit
from app.seed import create_building, demo_user, make_manager, make_owner, make_tenant, three_per_floor


def bearer(db, user):
    return {"Authorization": "Bearer " + sessions.create_session(db, user, None).access_token}


@pytest.fixture
def b(db):
    """Entrances А and Б managed separately: Мария manages А, Иван manages Б.
    Георги owns ап. 2 in А, Елена rents ап. 2, Петър owns ап. 1 in Б."""
    condos = create_building(
        db,
        name="Известия",
        address="ул. Известия 5",
        city="Плевен",
        mode=ManagementMode.SEPARATE,
        entrances={"А": three_per_floor(3), "Б": three_per_floor(3)},
        codes={"А": "NOTIFYTA", "Б": "NOTIFYTB"},
    )
    people = {
        "maria": demo_user(db, "maria.not@example.com", "Мария Иванова"),
        "ivan": demo_user(db, "ivan.not@example.com", "Иван Димитров"),
        "georgi": demo_user(db, "georgi.not@example.com", "Георги Петров"),
        "elena": demo_user(db, "elena.not@example.com", "Елена Стоянова"),
        "petar": demo_user(db, "petar.not@example.com", "Петър Николов"),
        "newcomer": demo_user(db, "new.not@example.com", "Нов Човек"),
    }
    make_manager(db, people["maria"], condos["А"])
    make_manager(db, people["ivan"], condos["Б"])
    make_owner(db, people["georgi"], find_unit(db, condos["А"], "А", "2"))
    make_tenant(db, people["elena"], find_unit(db, condos["А"], "А", "2"))
    make_owner(db, people["petar"], find_unit(db, condos["Б"], "Б", "1"))
    db.commit()
    data = {name: bearer(db, user) for name, user in people.items()}
    data |= {
        "building": str(condos["А"].building_id),
        "a": str(condos["А"].id),
        "a3": str(find_unit(db, condos["А"], "А", "3").id),
    }
    return data


def bell(client, b, who):
    return client.get("/api/notifications", headers=b[who]).json()


def kinds(client, b, who):
    return [n["kind"] for n in bell(client, b, who)["items"]]


def switch_off_everything(client, b, who):
    body = {"chat": False, "polls": False, "meetings": False, "issues": False, "finance": False}
    response = client.put(f"/api/profile/notifications/{b['building']}", headers=b[who], json=body)
    assert response.status_code == 200, response.text


def test_a_new_poll_reaches_the_condominium_but_not_its_author_or_the_other_entrance(client, b):
    switch_off_everything(client, b, "elena")
    body = {"question": "Да боядисаме ли входа?", "options": ["Да", "Не"], "days": 7, "condominiumId": b["a"]}
    assert (
        client.post(f"/api/buildings/{b['building']}/polls", headers=b["maria"], json=body).status_code == 201
    )

    [poll] = bell(client, b, "georgi")["items"]
    assert poll["kind"] == "POLL" and poll["params"]["question"] == "Да боядисаме ли входа?"
    assert poll["buildingName"] == "Известия" and poll["read"] is False
    assert kinds(client, b, "maria") == []  # the author
    assert kinds(client, b, "petar") == []  # entrance Б has its own polls
    assert kinds(client, b, "elena") == []  # switched polls off


def test_reading_one_and_reading_all(client, b):
    for question in ("Първи въпрос?", "Втори въпрос?"):
        body = {"question": question, "options": ["Да", "Не"], "days": 7, "condominiumId": b["a"]}
        client.post(f"/api/buildings/{b['building']}/polls", headers=b["maria"], json=body)
    data = bell(client, b, "georgi")
    assert data["unread"] == 2
    newest = data["items"][0]
    assert client.post(f"/api/notifications/{newest['id']}/read", headers=b["georgi"]).status_code == 204
    assert bell(client, b, "georgi")["unread"] == 1
    # Somebody else's notification cannot be touched.
    assert client.post(f"/api/notifications/{newest['id']}/read", headers=b["elena"]).status_code == 404
    assert client.post("/api/notifications/read-all", headers=b["georgi"]).status_code == 204
    assert bell(client, b, "georgi")["unread"] == 0


def test_join_requests_and_announcements_cannot_be_switched_off(client, b):
    switch_off_everything(client, b, "maria")
    asked = client.post(
        "/api/join-requests",
        headers=b["newcomer"],
        json={"code": "NOTIFYTA", "role": "OWNER", "unitIds": [b["a3"]]},
    )
    assert asked.status_code == 201
    [request] = bell(client, b, "maria")["items"]
    assert request["kind"] == "JOIN_REQUEST"
    assert (request["params"]["name"], request["params"]["unit"]) == ("Нов Човек", "3")
    assert kinds(client, b, "ivan") == []  # manages the other entrance

    client.post(f"/api/join-requests/{asked.json()[0]['id']}/approve", headers=b["maria"])
    due, decided = bell(client, b, "newcomer")["items"]  # newest first
    assert decided["kind"] == "JOIN_DECIDED" and decided["params"]["approved"] is True
    # ЗУЕС чл. 7, ал. 3: 15 days to give the data for the house book.
    assert due["kind"] == "HOUSE_BOOK_DUE" and due["params"]["unitId"] == b["a3"]

    switch_off_everything(client, b, "petar")
    sent = client.post(
        f"/api/buildings/{b['building']}/announcements",
        headers=b["maria"],
        json={"text": "Утре спира водата."},
    )
    assert sent.status_code in (200, 201), sent.text
    assert "ANNOUNCEMENT" in kinds(client, b, "petar")  # the whole building, settings or not
    assert "ANNOUNCEMENT" not in kinds(client, b, "maria")


def test_a_tenant_request_goes_to_the_owner_of_the_unit(client, b):
    unit = client.post("/api/join/lookup", headers=b["newcomer"], json={"code": "NOTIFYTA"}).json()
    a2 = next(u["id"] for u in unit["entrances"][0]["units"] if u["number"] == "2")
    client.post(
        "/api/join-requests",
        headers=b["newcomer"],
        json={"code": "NOTIFYTA", "role": "TENANT", "unitIds": [a2]},
    )
    assert kinds(client, b, "georgi") == ["JOIN_REQUEST"]
    assert kinds(client, b, "maria") == []


def test_the_author_hears_when_the_signal_moves(client, b):
    body = {"title": "Счупена лампа", "description": "На втория етаж", "entrance": "А", "floor": 2}
    issue = client.post(f"/api/buildings/{b['building']}/issues", headers=b["georgi"], json=body).json()
    client.post(f"/api/issues/{issue['id']}/status", headers=b["maria"], json={"status": "IN_PROGRESS"})
    [moved] = bell(client, b, "georgi")["items"]
    assert moved["kind"] == "ISSUE_STATUS" and moved["params"]["status"] == "IN_PROGRESS"
    assert moved["params"]["issueId"] == issue["id"]
