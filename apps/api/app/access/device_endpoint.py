"""The ESP32 side of unlocking: the WebSocket line every controller keeps open.

The messages are described in docs/esp32-protocol.md. In short: the controller connects out to
/api/devices/ws (so the device has no open port), proves who it is with its own secret key, sends
a pulse every 15 seconds and receives unlock commands over the same line.

`reg` is the device link of the access module (see device_link.py): main.py plugs it in as
`device_link.links`, so access/service.py asks it "is this controller online?" and "send this
command" without knowing anything about WebSockets.
"""

import asyncio
import contextlib
import json
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select

from app.access import service
from app.access.models import AccessDevice
from app.auth.tokens import safe_equal, sha256
from app.db import get_session_factory

logger = logging.getLogger("homevolve.devices")

router = APIRouter(tags=["devices"])

# The controller sends a pulse every 15 s; this long without any message means it is gone.
SILENCE_LIMIT = 40


class Register:
    """The controllers online right now: device id → its open line. One line per controller."""

    def __init__(self) -> None:
        self.connections: dict[uuid.UUID, WebSocket] = {}
        # The event loop the lines live on. send_unlock is called from ordinary (sync) request
        # handlers in worker threads, so it hands the sending over to this loop.
        self.loop: asyncio.AbstractEventLoop | None = None

    def is_online(self, device_id: uuid.UUID) -> bool:
        return device_id in self.connections

    def send_unlock(self, device_id: uuid.UUID, request_id: uuid.UUID, expires_at: datetime) -> bool:
        """Hands one command to the controller and returns at once, without waiting for it.

        The answer comes later as a "feedback" message and is handled in `initialize_ws`.
        """
        line = self.connections.get(device_id)
        if line is None or self.loop is None or self.loop.is_closed():
            return False
        command = {
            "type": "unlock",
            "request_id": str(request_id),
            # Unix time in seconds (UTC): easy to compare with the ESP32's NTP clock.
            "expires_at": int(expires_at.replace(tzinfo=UTC).timestamp()),
        }
        asyncio.run_coroutine_threadsafe(_send(line, command), self.loop)
        return True


reg = Register()


@router.websocket("/devices/ws")
async def initialize_ws(line: WebSocket) -> None:
    await line.accept()
    device_id: uuid.UUID | None = None
    try:
        # The first message must be "init" with the device id and its key.
        message = await asyncio.wait_for(line.receive_json(), timeout=SILENCE_LIMIT)
        # Checking the key needs the database, which is ordinary blocking code: worker thread.
        device_id = await run_in_threadpool(_signed_in, message)
        if device_id is None:
            # The same answer for every reason, so a stranger learns nothing; the log says which.
            await _refuse(line, "Init failed")
            return
        await line.send_json({"type": "success_init"})

        # The newest line wins: an older one for the same controller is most likely dead
        # (the ESP32 lost Wi-Fi and came back). The new line is stored first, so the old line's
        # `finally` sees it is no longer the current one and leaves the entry alone.
        old = reg.connections.get(device_id)
        reg.loop = asyncio.get_running_loop()
        reg.connections[device_id] = line
        if old is not None:
            await _close_quietly(old)

        while True:
            message = await asyncio.wait_for(line.receive_json(), timeout=SILENCE_LIMIT)
            kind = message.get("type") if isinstance(message, dict) else None
            match kind:
                case "pulse":
                    pass  # receiving it is all it takes: the silence timer starts again
                case "feedback":
                    if not await run_in_threadpool(_answered, device_id, message):
                        await _refuse(line, "Invalid JSON request")
                        return
                case _:
                    logger.info("Controller %s sent an unknown message type %r", device_id, kind)
                    await _refuse(line, "Invalid JSON request")
                    return

    except json.JSONDecodeError:
        await _refuse(line, "Invalid request format")
    except TimeoutError:
        logger.info("Controller %s was silent for %s s; closing its line", device_id, SILENCE_LIMIT)
        await _close_quietly(line)
    except WebSocketDisconnect:
        pass
    finally:
        # Forget the line only if it is still the current one for this controller.
        if device_id is not None and reg.connections.get(device_id) is line:
            del reg.connections[device_id]


def _signed_in(message: Any) -> uuid.UUID | None:
    """The device id if `message` is a valid "init" with the right key for a working controller."""
    if not isinstance(message, dict) or message.get("type") != "init":
        logger.info("Init refused: the first message is not an init")
        return None
    raw_id, key = message.get("id"), message.get("key")
    if not isinstance(raw_id, str) or not isinstance(key, str) or not key:
        logger.info("Init refused: id or key missing")
        return None
    try:
        device_id = uuid.UUID(raw_id)
    except ValueError:
        logger.info("Init refused: %r is not a device id", raw_id)
        return None

    with get_session_factory()() as db:
        device = db.scalar(
            select(AccessDevice).where(AccessDevice.id == device_id, AccessDevice.revoked_at.is_(None))
        )
    if device is None or device.key_hash is None:
        logger.info("Init refused: no working controller %s with a key", device_id)
        return None
    # Only the hash is stored; the key itself never is (and never goes to the log).
    if not safe_equal(device.key_hash, sha256(key)):
        logger.info("Init refused: wrong key for controller %s", device_id)
        return None
    return device_id


def _answered(device_id: uuid.UUID, message: dict) -> bool:
    """Passes a "feedback" message on to the access module. False when the message is malformed."""
    code = message.get("code")
    try:
        request_id = uuid.UUID(str(message.get("request_id")))
    except ValueError:
        logger.info("Controller %s sent feedback without a valid request_id", device_id)
        return False
    if not isinstance(code, int):
        logger.info("Controller %s sent feedback without a code", device_id)
        return False
    with get_session_factory()() as db:
        # The service checks that the command went to this controller, is still fresh and was
        # not answered before; anything else is ignored there.
        service.device_answered(db, device_id, request_id, executed=code == 200)
    return True


async def _send(line: WebSocket, message: dict) -> None:
    try:
        await line.send_json(message)
    except Exception:  # the line died meanwhile; the request simply expires (no answer)
        logger.info("A command could not be sent: the controller's line is gone")


async def _refuse(line: WebSocket, msg: str) -> None:
    """Tells the controller what went wrong in general terms, then closes the line."""
    with contextlib.suppress(Exception):  # it may already be gone
        await line.send_json({"type": "error", "msg": msg})
    await _close_quietly(line)


async def _close_quietly(line: WebSocket) -> None:
    """Closing a line that is already dead raises; here that is not an error."""
    with contextlib.suppress(Exception):
        await line.close()
