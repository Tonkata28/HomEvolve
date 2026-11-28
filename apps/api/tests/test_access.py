"""Unlocking an entrance (ACCESS01–08, AT08–AT12) against the real PostgreSQL test database.

The ESP32 side is replaced by a fake controller that records what it was sent, so these tests
check the rules of the server alone: who may open, idempotency, no queueing, answers and expiry.
"""

import uuid
from datetime import timedelta

import pytest

from app.access import device_link, service
from app.access.models import AccessDevice, UnlockRequest
from app.auth import sessions
from app.buildings.models import ManagementMode, Ownership
from app.buildings.setup import find_unit
from app.db import utcnow
from app.seed import create_building, demo_user, make_manager, make_owner, make_tenant, three_per_floor


class FakeController:
    """Plays the device link: says which controllers are online and keeps the commands it got."""

    def __init__(self) -> None:
        self.online: set[uuid.UUID] = set()
        self.sent: list[tuple[uuid.UUID, uuid.UUID]] = []
        self.accepts = True

    def is_online(self, device_id):
        return device_id in self.online

    def send_unlock(self, device_id, request_id, expires_at):
        assert timedelta(seconds=8) < expires_at - utcnow() <= timedelta(seconds=10)
        if self.accepts:
            self.sent.append((device_id, request_id))
        return self.accepts


@pytest.fixture
def controller(monkeypatch):
    fake = FakeController()
    monkeypatch.setattr(device_link, "links", fake)
    return fake


def bearer(db, user):
    return {"Authorization": "Bearer " + sessions.create_session(db, user, None).access_token}


@pytest.fixture
def b(db):
    """Entrances А and Б managed separately. Мария manages Б and lives nowhere here;
    Георги owns ап. 2 in А; Елена rents ап. 4 in А; a controller is fixed only on А."""
    condos = create_building(
        db,
        name="Достъп",
        address="ул. Достъп 1",
        city="София",
        mode=ManagementMode.SEPARATE,
        entrances={"А": three_per_floor(6), "Б": three_per_floor(6)},
        codes={"А": "ACCESSTA", "Б": "ACCESSTB"},
    )
    people = {
        "manager": demo_user(db, "manager.access@example.com", "Управител А"),
        "maria": demo_user(db, "maria.access@example.com", "Мария Иванова"),
        "georgi": demo_user(db, "georgi.access@example.com", "Георги Петров"),
        "elena": demo_user(db, "elena.access@example.com", "Елена Стоянова"),
        "stranger": demo_user(db, "stranger.access@example.com", "Външен Човек"),
    }
    make_manager(db, people["maria"], condos["Б"])
    make_manager(db, people["manager"], condos["А"])
    make_owner(db, people["georgi"], find_unit(db, condos["А"], "А", "2"))
    make_tenant(db, people["elena"], find_unit(db, condos["А"], "А", "4"))
    entrance_a = condos["А"].entrances[0]
    entrance_b = condos["Б"].entrances[0]
    device = AccessDevice(entrance_id=entrance_a.id, name="Главен вход")
    db.add(device)
    db.commit()
    data = {name: bearer(db, user) for name, user in people.items()}
    data |= {
        "building": str(condos["А"].building_id),
        "a": str(entrance_a.id),
        "b": str(entrance_b.id),
        "device": device.id,
        "georgi_id": people["georgi"].id,
    }
    return data


def press(client, b, who, entrance="a", client_id=None):
    body = {"clientId": str(client_id or uuid.uuid4())}
    return client.post(f"/api/entrances/{b[entrance]}/unlock", headers=b[who], json=body)


def test_each_person_sees_only_the_entrances_they_may_open(client, b, controller):
    controller.online.add(b["device"])
    georgi = client.get(f"/api/buildings/{b['building']}/access", headers=b["georgi"]).json()
    assert georgi["buildingName"] == "Достъп"
    assert [
        (e["entrance"], e["deviceName"], e["online"], e["relation"], e["unit"]) for e in georgi["entrances"]
    ] == [("А", "Главен вход", True, "OWNER", "2")]

    elena = client.get(f"/api/buildings/{b['building']}/access", headers=b["elena"]).json()
    assert [(e["entrance"], e["relation"], e["unit"]) for e in elena["entrances"]] == [("А", "TENANT", "4")]

    # The manager of Б opens Б; that entrance has no controller yet.
    maria = client.get(f"/api/buildings/{b['building']}/access", headers=b["maria"]).json()
    assert [(e["entrance"], e["deviceName"], e["online"], e["relation"]) for e in maria["entrances"]] == [
        ("Б", None, False, "MANAGER")
    ]

    assert client.get(f"/api/buildings/{b['building']}/access", headers=b["stranger"]).status_code == 404


def test_an_allowed_press_sends_one_command_and_the_answer_completes_it(client, db, b, controller):
    """AT08: allowed person, controller online."""
    controller.online.add(b["device"])
    response = press(client, b, "georgi")
    assert response.status_code == 201
    request = response.json()
    assert request["status"] == "SENT" and request["reason"] is None
    request_id = uuid.UUID(request["id"])
    assert controller.sent == [(b["device"], request_id)]

    # Only the controller the command went to may answer, and only once.
    assert not service.device_answered(db, uuid.uuid4(), request_id, True)
    assert service.device_answered(db, b["device"], request_id, True)
    assert not service.device_answered(db, b["device"], request_id, False)

    status = client.get(f"/api/access/requests/{request_id}", headers=b["georgi"]).json()
    assert status["status"] == "EXECUTED" and status["finishedAt"] is not None
    # Nobody else can look at it.
    assert client.get(f"/api/access/requests/{request_id}", headers=b["elena"]).status_code == 404


def test_a_controller_error_is_reported(client, db, b, controller):
    controller.online.add(b["device"])
    request_id = uuid.UUID(press(client, b, "elena").json()["id"])
    assert service.device_answered(db, b["device"], request_id, False)
    status = client.get(f"/api/access/requests/{request_id}", headers=b["elena"]).json()
    assert (status["status"], status["reason"]) == ("FAILED", "DEVICE_ERROR")


def test_a_person_without_a_right_is_refused_and_it_is_recorded(client, db, b, controller):
    """AT09: Георги lives in А and may not open Б. A stranger learns nothing at all."""
    controller.online.add(b["device"])
    refused = press(client, b, "georgi", "b").json()
    assert (refused["status"], refused["reason"]) == ("DENIED", "NOT_ALLOWED")
    assert press(client, b, "stranger").status_code == 404
    assert controller.sent == []
    assert db.query(UnlockRequest).filter_by(status="DENIED").count() == 1


def test_a_right_taken_away_works_at_once(client, db, b, controller):
    """AT10: the ownership ends, and the next press is refused without signing in again."""
    controller.online.add(b["device"])
    assert press(client, b, "georgi").json()["status"] == "SENT"
    db.query(Ownership).filter(Ownership.person.has(user_id=b["georgi_id"])).update(
        {"ended_at": utcnow()}, synchronize_session=False
    )
    db.commit()
    # Георги no longer belongs to the building at all.
    assert press(client, b, "georgi").status_code == 404
    assert len(controller.sent) == 1


def test_the_same_press_sent_twice_opens_once(client, b, controller):
    """AT11: a double tap or a retried network call carries the same clientId."""
    controller.online.add(b["device"])
    client_id = uuid.uuid4()
    first = press(client, b, "georgi", client_id=client_id).json()
    second = press(client, b, "georgi", client_id=client_id).json()
    assert first["id"] == second["id"]
    assert len(controller.sent) == 1


def test_nothing_is_queued_for_a_controller_that_is_offline(client, b, controller):
    """AT12: offline means failed now, not opened later."""
    offline = press(client, b, "georgi").json()
    assert (offline["status"], offline["reason"]) == ("FAILED", "DEVICE_OFFLINE")
    no_device = press(client, b, "maria", "b").json()
    assert (no_device["status"], no_device["reason"]) == ("FAILED", "NO_DEVICE")

    # Online, but the line broke while handing the command over.
    controller.online.add(b["device"])
    controller.accepts = False
    broken = press(client, b, "georgi").json()
    assert (broken["status"], broken["reason"]) == ("FAILED", "DEVICE_OFFLINE")
    assert controller.sent == []


def test_feedback_after_the_16_second_door_cycle_is_accepted(client, db, b, controller):
    controller.online.add(b["device"])
    request_id = uuid.UUID(press(client, b, "georgi").json()["id"])
    # After a 16-second cycle, the 10-second start deadline expired 6 seconds ago.
    db.query(UnlockRequest).filter_by(id=request_id).update({"expires_at": utcnow() - timedelta(seconds=6)})
    db.commit()
    status = client.get(f"/api/access/requests/{request_id}", headers=b["georgi"]).json()
    assert status["status"] == "SENT"
    assert service.device_answered(db, b["device"], request_id, True)
    status = client.get(f"/api/access/requests/{request_id}", headers=b["georgi"]).json()
    assert status["status"] == "EXECUTED"


def test_an_unanswered_command_expires_and_a_late_answer_is_ignored(client, db, b, controller):
    controller.online.add(b["device"])
    request_id = uuid.UUID(press(client, b, "georgi").json()["id"])
    db.query(UnlockRequest).filter_by(id=request_id).update(
        {"expires_at": utcnow() - service.ANSWER_GRACE - timedelta(seconds=1)}
    )
    db.commit()
    status = client.get(f"/api/access/requests/{request_id}", headers=b["georgi"]).json()
    assert (status["status"], status["reason"]) == ("EXPIRED", "NO_ANSWER")
    assert not service.device_answered(db, b["device"], request_id, True)


def test_presses_are_limited(client, b, controller, monkeypatch):
    monkeypatch.setattr(service, "limiter_enabled", lambda: True)
    for _ in range(service.UNLOCKS_PER_MINUTE):
        assert press(client, b, "georgi").status_code == 201
    assert press(client, b, "georgi").status_code == 429


@pytest.mark.parametrize("who", ["manager", "elena"])
def test_restricted_controller_is_hidden_and_cannot_be_operated_by_other_members(
    client, db, b, controller, who
):
    device = db.get(AccessDevice, b["device"])
    device.allowed_user_id = b["georgi_id"]
    db.commit()
    controller.online.add(b["device"])
    own = client.get(f"/api/buildings/{b['building']}/access", headers=b["georgi"]).json()
    assert own["entrances"][0]["deviceName"] == "Главен вход"
    other = client.get(f"/api/buildings/{b['building']}/access", headers=b[who]).json()
    entrance = next(e for e in other["entrances"] if e["entranceId"] == b["a"])
    assert entrance["deviceName"] is None and not entrance["online"]
    # A direct API request must also be refused, regardless of the hidden button.
    refused = press(client, b, who).json()
    assert (refused["status"], refused["reason"]) == ("DENIED", "NOT_ALLOWED")
    assert controller.sent == []
    assert press(client, b, "georgi").json()["status"] == "SENT"
    assert len(controller.sent) == 1


def test_restricted_controller_still_requires_entrance_membership(client, db, b, controller):
    device = db.get(AccessDevice, b["device"])
    device.allowed_user_id = b["georgi_id"]
    db.commit()
    controller.online.add(b["device"])
    db.query(Ownership).filter(Ownership.person.has(user_id=b["georgi_id"])).update(
        {"ended_at": utcnow()}, synchronize_session=False
    )
    db.commit()
    assert press(client, b, "georgi").status_code == 404
    assert controller.sent == []
