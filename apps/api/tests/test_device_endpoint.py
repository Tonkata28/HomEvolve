"""Friend's init/pulse/unlock/feedback contract, tested against the real API."""

import hashlib
import hmac
import time
import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from starlette.websockets import WebSocketDisconnect

from app.access import device_endpoint, device_link
from app.access.device_connections import HEARTBEAT_TIMEOUT, DeviceConnections
from app.access.device_security import derive_key
from app.access.models import AccessDevice
from app.config import get_settings
from app.db import utcnow
from app.main import app
from tests.test_access import b as b


@pytest.fixture
def live(monkeypatch):
    monkeypatch.setattr(
        get_settings(), "device_master_key", SecretStr("test-device-master-key-32-characters-long")
    )
    registry = DeviceConnections()
    monkeypatch.setattr(app.state, "device_connections", registry, raising=False)
    monkeypatch.setattr(device_link, "links", registry)
    with TestClient(app) as client:
        yield client, registry


def init(line, b, key=None):
    line.send_json(
        {
            "type": "init",
            "id": str(b["device"]),
            "key": derive_key(b["device"], 1) if key is None else key,
            "extra": "ignored",
        }
    )
    ready = line.receive_json()
    assert ready["type"] == "success_init"
    assert uuid.UUID(ready["connection_id"])
    return ready


def press(client, b, client_id=None):
    return client.post(
        f"/api/entrances/{b['a']}/unlock",
        headers=b["georgi"],
        json={"clientId": str(client_id or uuid.uuid4())},
    )


def error_closed(line, code=4400, message="Invalid JSON request"):
    assert line.receive_json() == {"type": "error", "msg": message}
    with pytest.raises(WebSocketDisconnect) as closed:
        line.receive_json()
    assert closed.value.code == code


def wait_status(client, b, request_id, expected):
    for _ in range(100):
        result = client.get(f"/api/access/requests/{request_id}", headers=b["georgi"]).json()
        if result["status"] == expected:
            return result
        time.sleep(0.01)
    raise AssertionError(f"Request did not reach {expected}")


def test_init_unlock_feedback_roundtrip_and_idempotency(live, b):
    client, registry = live
    with client.websocket_connect("/api/devices/ws") as line:
        ready = init(line, b)
        assert registry.is_online(b["device"])
        idempotency = uuid.uuid4()
        response = press(client, b, idempotency)
        assert response.status_code == 201 and response.json()["status"] == "SENT"
        command = line.receive_json()
        assert command["type"] == "unlock"
        assert command["request_id"] == response.json()["id"]
        assert type(command["expires_at"]) is int
        canonical = (
            f"v2|{b['device']}|{ready['connection_id']}|{response.json()['id']}"
            f"|unlock|{command['expires_at']}"
        )
        expected = hmac.new(
            derive_key(b["device"], 1).encode(), canonical.encode(), hashlib.sha256
        ).hexdigest()
        assert hmac.compare_digest(command["signature"], expected)
        assert 0 < command["expires_at"] - time.time() <= 10
        assert press(client, b, idempotency).json()["id"] == response.json()["id"]
        assert press(client, b).json()["status"] == "FAILED"
        feedback = {
            "type": "feedback",
            "request_id": command["request_id"],
            "code": 200,
            "extra": "ignored",
            "connection_id": "also ignored in feedback",
        }
        line.send_json(feedback)
        wait_status(client, b, command["request_id"], "EXECUTED")
        line.send_json(feedback)  # no reply and no second execution
        line.send_json({"type": "pulse", "extra": {"ignored": True}})
        line.send_json({"type": "unknown"})
        error_closed(line)  # proves there was no pong/result_ack before this error
    assert not registry.is_online(b["device"])
    assert press(client, b).json()["reason"] == "DEVICE_OFFLINE"


@pytest.mark.parametrize(
    "kind",
    [
        "bad_key",
        "unknown",
        "malformed",
        "oversized",
        "numeric_id",
        "missing_id",
        "missing_key",
        "old_auth",
        "invalid_json",
        "array",
    ],
)
def test_invalid_initialization_sends_error_before_close(live, b, kind):
    client, registry = live
    with client.websocket_connect("/api/devices/ws") as line:
        body = {"type": "init", "id": str(b["device"]), "key": "0" * 64}
        if kind == "unknown":
            body["id"] = str(uuid.uuid4())
        if kind == "numeric_id":
            body["id"] = 123
        if kind == "malformed":
            body["id"] = "vhod-a"
        if kind == "oversized":
            body["key"] = "a" * 3000
        if kind == "missing_id":
            del body["id"]
        if kind == "missing_key":
            del body["key"]
        if kind == "old_auth":
            body["type"] = "auth"
        if kind == "invalid_json":
            line.send_text("not-json")
        elif kind == "array":
            line.send_json([])
        else:
            line.send_json(body)
        if kind in {"bad_key", "unknown"}:
            error_closed(line, 4401, "Initialization failed")
        else:
            error_closed(line)
    assert not registry.is_online(b["device"])


@pytest.mark.parametrize(
    "kind",
    [
        "wrong_request",
        "missing_request",
        "numeric_request",
        "missing_code",
        "boolean_code",
        "string_code",
        "float_code",
        "out_of_range",
    ],
)
def test_feedback_required_fields_and_request_binding(live, b, kind):
    client, _ = live
    with client.websocket_connect("/api/devices/ws") as line:
        init(line, b)
        request = press(client, b).json()
        line.receive_json()
        body = {"type": "feedback", "request_id": request["id"], "code": 200}
        if kind == "wrong_request":
            body["request_id"] = str(uuid.uuid4())
        if kind == "missing_request":
            del body["request_id"]
        if kind == "numeric_request":
            body["request_id"] = 123
        if kind == "missing_code":
            del body["code"]
        if kind == "boolean_code":
            body["code"] = True
        if kind == "string_code":
            body["code"] = "200"
        if kind == "float_code":
            body["code"] = 200.0
        if kind == "out_of_range":
            body["code"] = 600
        line.send_json(body)
        error_closed(line)
    wait_status(client, b, request["id"], "FAILED")


@pytest.mark.parametrize("code", [408, 409, 500])
def test_failure_feedback_is_not_success(live, b, code):
    client, _ = live
    with client.websocket_connect("/api/devices/ws") as line:
        init(line, b)
        request = press(client, b).json()
        line.receive_json()
        line.send_json({"type": "feedback", "request_id": request["id"], "code": code})
        result = wait_status(client, b, request["id"], "FAILED")
        assert result["reason"] == "DEVICE_ERROR"


def test_rotation_revocation_and_replaced_socket(live, b, db):
    client, registry = live
    with client.websocket_connect("/api/devices/ws") as old:
        init(old, b)
        with client.websocket_connect("/api/devices/ws") as current:
            init(current, b)
            with pytest.raises(WebSocketDisconnect) as closed:
                old.receive_json()
            assert closed.value.code == 4001
            assert registry.is_online(b["device"])
            device = db.get(AccessDevice, b["device"])
            device.key_version = 2
            db.commit()
            assert not registry.is_online(b["device"])
            current.send_json({"type": "pulse"})
            error_closed(current, 4401, "Device authentication revoked")
    with client.websocket_connect("/api/devices/ws") as line:
        init(line, b, derive_key(b["device"], 2))
        device.revoked_at = utcnow()
        db.commit()
        assert not registry.is_online(b["device"])
        line.send_json({"type": "pulse"})
        error_closed(line, 4401, "Device authentication revoked")


def test_disconnected_commands_are_not_queued(live, b):
    client, registry = live
    with client.websocket_connect("/api/devices/ws") as line:
        init(line, b)
        response = press(client, b).json()
        line.receive_json()
    assert not registry.is_online(b["device"])
    with client.websocket_connect("/api/devices/ws") as fresh:
        init(fresh, b)
        assert registry.lines[b["device"]].pending is None
        fresh.send_json({"type": "pulse"})
        fresh.send_json({"type": "unknown"})
        error_closed(fresh)
    wait_status(client, b, response["id"], "FAILED")


def test_expired_and_stale_connections_refused(live, b):
    client, registry = live
    assert HEARTBEAT_TIMEOUT == 40
    with client.websocket_connect("/api/devices/ws") as line:
        init(line, b)
        assert not registry.send_unlock(b["device"], uuid.uuid4(), utcnow() - timedelta(seconds=1))
        registry.lines[b["device"]].last_seen -= HEARTBEAT_TIMEOUT + 1
        assert not registry.is_online(b["device"])
        assert press(client, b).json()["reason"] == "DEVICE_OFFLINE"


def test_missing_pulse_closes_connection(live, b, monkeypatch):
    client, _ = live
    monkeypatch.setattr(device_endpoint, "HEARTBEAT_TIMEOUT", 0.1)
    with client.websocket_connect("/api/devices/ws") as line:
        init(line, b)
        error_closed(line)


def test_wrong_entrance_permissions_still_denied(live, b):
    client, _ = live
    with client.websocket_connect("/api/devices/ws") as line:
        init(line, b)
        result = client.post(
            f"/api/entrances/{b['a']}/unlock", headers=b["maria"], json={"clientId": str(uuid.uuid4())}
        )
        assert result.json()["status"] == "DENIED"
        line.send_json({"type": "pulse"})
        line.send_json({"type": "unknown"})
        error_closed(line)


def test_a_command_the_controller_never_answers_does_not_block_the_entrance(live, b, db):
    """The ESP32 drops some commands without feedback (clock not set yet, signature mismatch,
    seen id). Once nobody waits for such a command any more, the next press must get through."""
    from app.access import service
    from app.access.models import UnlockRequest

    client, registry = live
    with client.websocket_connect("/api/devices/ws") as line:
        init(line, b)
        first = press(client, b).json()
        line.receive_json()  # dropped on the device: no feedback ever comes

        # While the first command can still be answered, the controller is busy.
        assert press(client, b).json()["reason"] == "DEVICE_OFFLINE"

        # Time passes: the request has expired, and the registry no longer waits for it.
        db.query(UnlockRequest).filter_by(id=first["id"]).update(
            {"expires_at": utcnow() - service.ANSWER_GRACE - timedelta(seconds=1)}
        )
        db.commit()
        registry.lines[b["device"]].pending_until = utcnow() - timedelta(seconds=1)
        assert wait_status(client, b, first["id"], "EXPIRED")

        third = press(client, b).json()
        assert third["status"] == "SENT"
        assert line.receive_json()["request_id"] == third["id"]

        # A very late answer to the abandoned command is ignored, and the line stays open.
        line.send_json({"type": "feedback", "request_id": first["id"], "code": 200})
        line.send_json({"type": "feedback", "request_id": third["id"], "code": 200})
        assert wait_status(client, b, third["id"], "EXECUTED")
        assert wait_status(client, b, first["id"], "EXPIRED")
