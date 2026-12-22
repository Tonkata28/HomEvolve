"""Native WebSocket endpoint for ESP32 (not Socket.IO). Init is the first client frame."""

import asyncio
import json
import uuid
from contextlib import suppress

from anyio import CancelScope
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

from app.access import device_security, service
from app.access.device_connections import HEARTBEAT_TIMEOUT, Connection, DeviceConnections
from app.config import get_settings
from app.db import get_session_factory
from app.rate_limit import limiter

router = APIRouter(tags=["devices"])
MAX_FRAME = 2048


async def read(line: WebSocket, timeout: float) -> dict:
    raw = await asyncio.wait_for(line.receive_text(), timeout)
    if len(raw) > MAX_FRAME:
        raise ValueError("frame too large")
    body = json.loads(raw)
    if not isinstance(body, dict):
        raise ValueError("expected object")
    return body


def answer(device_id: uuid.UUID, request_id: uuid.UUID, executed: bool) -> bool:
    with get_session_factory()() as db:
        return service.device_answered(db, device_id, request_id, executed)


async def fail(line: WebSocket, message: str = "Invalid JSON request", code: int = 4400) -> None:
    """Errors contain no echoed payload or secret; always followed by a close frame."""
    with suppress(RuntimeError, WebSocketDisconnect, OSError):
        await asyncio.wait_for(line.send_json({"type": "error", "msg": message}), 5)
        await line.close(code=code)


async def writer(entry: Connection) -> None:
    try:
        while True:
            message = await entry.outbound.get()
            await asyncio.wait_for(entry.socket.send_json(message), 5)
    except (TimeoutError, RuntimeError, WebSocketDisconnect, OSError):
        await fail(entry.socket, "Connection failed", 1011)


async def watch_pending(entry: Connection, registry: DeviceConnections) -> None:
    while True:
        await asyncio.sleep(1)
        if registry.expire_pending(entry):
            # Reconnect creates a new connection_id and discards old queued work on the ESP32.
            with suppress(RuntimeError, WebSocketDisconnect, OSError):
                await entry.socket.close(code=4002)
            return


@router.websocket("/devices/ws")
async def controller(line: WebSocket) -> None:
    await line.accept()
    if not get_settings().device_master_key.get_secret_value():
        await fail(line, "Device connections are not configured", 1013)
        return
    address = line.client.host if line.client else "unknown"
    if not limiter.hit(f"device-auth:{address}", 30):
        await fail(line, "Too many initialization attempts", 4429)
        return
    try:
        body = await read(line, 10)
        if (
            body.get("type") != "init"
            or not isinstance(body.get("key"), str)
            or not isinstance(body.get("id"), str)
        ):
            raise ValueError("expected init")
        if len(body["key"]) != 64 or any(c not in "0123456789abcdef" for c in body["key"]):
            raise ValueError("invalid key")
        device_id = uuid.UUID(body["id"])
    except TimeoutError:
        await fail(line, "Initialization timed out", 4401)
        return
    except WebSocketDisconnect:
        return
    except (ValueError, KeyError, TypeError, RuntimeError):
        await fail(line)
        return
    identity = await run_in_threadpool(device_security.authenticate, device_id, body["key"])
    if not identity:
        await fail(line, "Initialization failed", 4401)
        return
    key, version = identity
    registry: DeviceConnections = line.app.state.device_connections
    entry = Connection(device_id, key, version, line, asyncio.get_running_loop())
    previous = registry.attach(entry)
    task = None
    watchdog = None
    try:
        if previous:
            await previous.socket.close(code=4001)
        await line.send_json({"type": "success_init", "connection_id": entry.id})
        task = asyncio.create_task(writer(entry))
        watchdog = asyncio.create_task(watch_pending(entry, registry))
        try:
            while True:
                body = await read(line, HEARTBEAT_TIMEOUT)
                kind = body.get("type")
                # A pulse comes every second and must not touch the database: that would keep it awake
                # all day (Neon quota). A revoked device still cannot open anything, because
                # is_online reads the key version again before every command.
                if entry.revoked or (
                    kind == "feedback"
                    and await run_in_threadpool(device_security.active_version, device_id) != version
                ):
                    # Stop the only other socket writer before emitting the final error.
                    task.cancel()
                    with suppress(asyncio.CancelledError):
                        await task
                    await fail(line, "Device authentication revoked", 4401)
                    break
                if kind == "pulse":
                    registry.touch(entry)  # no reply: the protocol only requires a client pulse
                elif kind == "feedback":
                    if (
                        not isinstance(body.get("request_id"), str)
                        or type(body.get("code")) is not int
                        or not 100 <= body["code"] <= 599
                    ):
                        raise ValueError("invalid feedback")
                    request_id = uuid.UUID(body["request_id"])
                    code = body["code"]
                    if entry.last_result == (request_id, code):
                        registry.touch(entry)
                        continue  # identical feedback is harmless; never execute it again
                    if request_id != entry.pending:
                        raise ValueError("feedback does not match this connection's command")
                    await run_in_threadpool(answer, device_id, request_id, code == 200)
                    entry.last_result = (request_id, code)
                    registry.completed(entry, request_id)
                    registry.touch(entry)
                else:
                    raise ValueError("unknown message")
        except (ValueError, KeyError, TypeError, TimeoutError, asyncio.QueueFull):
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
            await fail(line)
    except (WebSocketDisconnect, RuntimeError, OSError):
        pass
    finally:
        pending = registry.detach(entry)
        # Finish the saved request even if the ASGI scope is cancelled during disconnection.
        with CancelScope(shield=True):
            if watchdog:
                watchdog.cancel()
                with suppress(asyncio.CancelledError):
                    await watchdog
            if task:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
            if pending:
                await run_in_threadpool(answer, device_id, pending, False)
