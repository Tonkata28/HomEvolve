"""A single-process, thread-safe DeviceLink. A command belongs to one live connection only."""

import asyncio
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime

from fastapi import WebSocket

from app.access import device_security
from app.access.timing import ANSWER_GRACE
from app.db import utcnow

# Firmware sends a JSON pulse every second; tolerate two missed intervals.
HEARTBEAT_TIMEOUT = 3


@dataclass(eq=False)
class Connection:
    device_id: uuid.UUID
    key: str = field(repr=False)
    version: int
    socket: WebSocket = field(repr=False)
    loop: asyncio.AbstractEventLoop = field(repr=False)
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    last_seen: float = field(default_factory=time.monotonic)
    outbound: asyncio.Queue = field(default_factory=lambda: asyncio.Queue(maxsize=4), repr=False)
    pending: uuid.UUID | None = None
    pending_until: datetime | None = None
    alive: bool = True
    revoked: bool = False  # seen by is_online; the socket is closed at the next pulse
    last_result: tuple[uuid.UUID, int] | None = None


class DeviceConnections:
    def __init__(self) -> None:
        self.lines: dict[uuid.UUID, Connection] = {}
        self.lock = threading.RLock()

    def attach(self, entry: Connection) -> Connection | None:
        with self.lock:
            previous = self.lines.get(entry.device_id)
            if previous:
                previous.alive = False
            self.lines[entry.device_id] = entry
            return previous

    def detach(self, entry: Connection) -> uuid.UUID | None:
        with self.lock:
            entry.alive = False
            if self.lines.get(entry.device_id) is entry:
                del self.lines[entry.device_id]
            request_id, entry.pending = entry.pending, None
            entry.pending_until = None
            return request_id

    def is_online(self, device_id: uuid.UUID) -> bool:
        with self.lock:
            entry = self.lines.get(device_id)
            present = bool(entry and entry.alive and time.monotonic() - entry.last_seen < HEARTBEAT_TIMEOUT)
        # Re-read revocation/version for each app request, including immediately after rotation.
        if not present or entry is None:
            return False
        if device_security.active_version(device_id) != entry.version:
            entry.revoked = True
            return False
        return True

    def send_unlock(self, device_id: uuid.UUID, request_id: uuid.UUID, expires_at: datetime) -> bool:
        if not self.is_online(device_id):
            return False
        with self.lock:
            entry = self.lines.get(device_id)
            if (
                not entry
                or not entry.alive
                or entry.pending
                or expires_at <= utcnow()
                or entry.loop.is_closed()
            ):
                return False
            entry.pending = request_id
            entry.pending_until = expires_at + ANSWER_GRACE
            payload = device_security.command(device_id, entry.id, request_id, expires_at, entry.key)
            try:
                # The sync access service runs in another thread. Never write to a socket there.
                entry.loop.call_soon_threadsafe(self._enqueue, entry, payload)
            except RuntimeError:
                entry.pending = None
                entry.pending_until = None
                return False
            return True

    def _enqueue(self, entry: Connection, payload: dict) -> None:
        with self.lock:
            current = self.lines.get(entry.device_id) is entry and entry.alive
        if not current:
            return  # its disconnect handler fails the in-flight request; never redirect it
        try:
            entry.outbound.put_nowait(payload)
        except asyncio.QueueFull:
            asyncio.create_task(entry.socket.close(code=1013))

    def expire_pending(self, entry: Connection) -> bool:
        """Retire this connection after an unanswered cycle; never reuse or resend its command."""
        with self.lock:
            if (
                self.lines.get(entry.device_id) is entry
                and entry.pending is not None
                and entry.pending_until is not None
                and utcnow() > entry.pending_until
            ):
                entry.alive = False  # reject new work before the asynchronous close
                return True
            return False

    def touch(self, entry: Connection) -> None:
        with self.lock:
            entry.last_seen = time.monotonic()

    def completed(self, entry: Connection, request_id: uuid.UUID) -> None:
        with self.lock:
            if entry.pending == request_id:
                entry.pending = None
                entry.pending_until = None

    async def close(self) -> None:
        with self.lock:
            entries = list(self.lines.values())
        for entry in entries:
            await entry.socket.close(code=1001)
