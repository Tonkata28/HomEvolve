"""The ESP32 line (docs/esp32-protocol.md) against the real app: the test plays the controller.

Together with test_access.py this covers the whole path: a press in the app → the command on the
controller's line → its feedback → the request's status in the app.
"""

import time
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from starlette.websockets import WebSocketDisconnect

from app.access.device_endpoint import reg
from app.access.models import AccessDevice
from app.auth import sessions
from app.auth.tokens import sha256
from app.buildings.models import ManagementMode
from app.buildings.setup import find_unit
from app.seed import create_building, demo_user, make_owner, three_per_floor

KEY = "the-controllers-secret-key"


@pytest.fixture
def b(db):
    """Георги owns ап. 2 in А; the controller on А has the key KEY."""
    condos = create_building(
        db,
        name="Линия",
        address="ул. Линия 1",
        city="София",
        mode=ManagementMode.SEPARATE,
        entrances={"А": three_per_floor(6)},
        codes={"А": "DEVLINEA"},
    )
    georgi = demo_user(db, "georgi.line@example.com", "Георги Петров")
    make_owner(db, georgi, find_unit(db, condos["А"], "А", "2"))
    entrance = condos["А"].entrances[0]
    device = AccessDevice(entrance_id=entrance.id, name="Главен вход", key_hash=sha256(KEY))
    db.add(device)
    db.commit()
    return {
        "building": str(condos["А"].building_id),
        "entrance": str(entrance.id),
        "device": device.id,
        "georgi": {"Authorization": "Bearer " + sessions.create_session(db, georgi, None).access_token},
    }


def init(line, device_id, key=KEY):
    line.send_json({"type": "init", "id": str(device_id), "key": key})
    return line.receive_json()


def online(client, b) -> bool:
    access = client.get(f"/api/buildings/{b['building']}/access", headers=b["georgi"]).json()
    return access["entrances"][0]["online"]


def press(client, b):
    body = {"clientId": str(uuid.uuid4())}
    return client.post(f"/api/entrances/{b['entrance']}/unlock", headers=b["georgi"], json=body).json()


def status_once_answered(client, b, request_id):
    """The feedback is handled on the server's side of the line a moment later."""
    for _ in range(40):
        status = client.get(f"/api/access/requests/{request_id}", headers=b["georgi"]).json()
        if status["status"] != "SENT":
            return status
        time.sleep(0.05)
    return status


def test_the_right_key_signs_in_and_the_controller_is_online_while_connected(client, b):
    assert not online(client, b)
    with client.websocket_connect("/api/devices/ws") as line:
        assert init(line, b["device"]) == {"type": "success_init"}
        line.send_json({"type": "pulse"})
        assert online(client, b)
    for _ in range(40):  # the server notices the closed line a moment later
        if not online(client, b):
            break
        time.sleep(0.05)
    assert not online(client, b)


@pytest.mark.parametrize(
    "first",
    [
        {"type": "init", "key": KEY},  # no id
        {"type": "init", "id": "not-a-uuid", "key": KEY},
        {"type": "init", "id": str(uuid.uuid4()), "key": KEY},  # unknown controller
        {"type": "pulse"},  # not an init
        [1, 2, 3],  # valid JSON, not an object
    ],
)
def test_a_bad_init_is_refused_with_the_same_answer(client, b, first):
    with client.websocket_connect("/api/devices/ws") as line:
        line.send_json(first)
        assert line.receive_json() == {"type": "error", "msg": "Init failed"}
        with pytest.raises(WebSocketDisconnect):
            line.receive_json()


def test_a_wrong_key_or_a_controller_without_a_key_is_refused(client, db, b):
    with client.websocket_connect("/api/devices/ws") as line:
        assert init(line, b["device"], key="guess") == {"type": "error", "msg": "Init failed"}

    db.query(AccessDevice).filter_by(id=b["device"]).update({"key_hash": None})
    db.commit()
    with client.websocket_connect("/api/devices/ws") as line:
        assert init(line, b["device"]) == {"type": "error", "msg": "Init failed"}


def test_a_press_reaches_the_controller_and_its_feedback_completes_the_request(client, b):
    """AT08 end to end: allowed person, controller online, it confirms."""
    with client.websocket_connect("/api/devices/ws") as line:
        init(line, b["device"])
        request = press(client, b)
        assert request["status"] == "SENT"

        command = line.receive_json()
        assert command["type"] == "unlock"
        assert command["request_id"] == request["id"]
        # Unix seconds, about 10 s ahead.
        left = datetime.fromtimestamp(command["expires_at"], UTC) - datetime.now(UTC)
        assert timedelta(seconds=7) < left <= timedelta(seconds=11)

        line.send_json({"type": "feedback", "request_id": command["request_id"], "code": 200})
        assert status_once_answered(client, b, request["id"])["status"] == "EXECUTED"


def test_a_failure_code_from_the_controller_fails_the_request(client, b):
    with client.websocket_connect("/api/devices/ws") as line:
        init(line, b["device"])
        request = press(client, b)
        command = line.receive_json()
        line.send_json({"type": "feedback", "request_id": command["request_id"], "code": 500})
        status = status_once_answered(client, b, request["id"])
        assert (status["status"], status["reason"]) == ("FAILED", "DEVICE_ERROR")


def test_unknown_or_malformed_messages_close_the_line(client, b):
    with client.websocket_connect("/api/devices/ws") as line:
        init(line, b["device"])
        line.send_json({"type": "hello"})
        assert line.receive_json() == {"type": "error", "msg": "Invalid JSON request"}

    with client.websocket_connect("/api/devices/ws") as line:
        init(line, b["device"])
        line.send_json({"type": "feedback", "code": 200})  # no request_id
        assert line.receive_json() == {"type": "error", "msg": "Invalid JSON request"}

    with client.websocket_connect("/api/devices/ws") as line:
        line.send_text("hello")
        assert line.receive_json() == {"type": "error", "msg": "Invalid request format"}


def test_a_new_line_replaces_the_old_one_and_the_old_one_does_not_take_it_offline(client, b):
    """The ESP32 lost Wi-Fi and reconnected before the server noticed the old line was dead."""
    with client.websocket_connect("/api/devices/ws") as old:
        init(old, b["device"])
        with client.websocket_connect("/api/devices/ws") as new:
            init(new, b["device"])
            with pytest.raises(WebSocketDisconnect):
                old.receive_json()  # the server closed the old line
            time.sleep(0.1)  # let the old line's handler finish
            assert online(client, b)
            assert reg.connections[b["device"]] is not None

            request = press(client, b)
            assert new.receive_json()["request_id"] == request["id"]  # the command went to the new line
