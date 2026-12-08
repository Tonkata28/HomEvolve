"""Real time: the server tells open apps "something changed" over a WebSocket.

An ordinary request is a letter and its answer: the app asks, the server replies. A WebSocket is an
open phone line: once the app has connected, the server can speak first. We use it for one thing
only, a short nudge such as {"type": "chat", "conversationId": …}. The app then asks for the new
data with an ordinary request, where every permission is checked as usual. So nothing private ever
travels over the line, and an app that missed a nudge (sleeping phone, lost connection) simply
reloads when it reconnects.

The one exception is „<име> пише…“ in the chat: it carries the writer's name, which the people in
that conversation see anyway, and only to them (app/chat/router.py).

The API runs as a single process, so the open lines can live in memory. With several processes
this would move to PostgreSQL LISTEN/NOTIFY or Redis, behind the same `publish` function.
"""

import asyncio
import logging
import uuid
from collections import defaultdict
from collections.abc import Iterable

from fastapi import WebSocket

logger = logging.getLogger("homevolve.realtime")


class Hub:
    def __init__(self) -> None:
        self._lines: dict[uuid.UUID, set[WebSocket]] = defaultdict(set)
        # The event loop the WebSockets live on. Ordinary (sync) endpoints run in worker threads,
        # so they hand their nudges over to this loop instead of sending themselves.
        self.loop: asyncio.AbstractEventLoop | None = None

    def connect(self, user_id: uuid.UUID, line: WebSocket) -> None:
        self.loop = asyncio.get_running_loop()
        self._lines[user_id].add(line)

    def disconnect(self, user_id: uuid.UUID, line: WebSocket) -> None:
        self._lines[user_id].discard(line)
        if not self._lines[user_id]:
            del self._lines[user_id]

    def online(self, user_id: uuid.UUID) -> bool:
        return user_id in self._lines

    def publish(self, user_ids: Iterable[uuid.UUID], event: dict) -> None:
        """Nudges these people's open apps. Safe to call from any thread; never waits."""
        if self.loop is None or self.loop.is_closed():
            return  # nobody has connected yet
        asyncio.run_coroutine_threadsafe(self._send(set(user_ids), event), self.loop)

    async def _send(self, user_ids: set[uuid.UUID], event: dict) -> None:
        for user_id in user_ids:
            for line in list(self._lines.get(user_id, ())):
                try:
                    await line.send_json(event)
                except Exception:  # the phone went away mid-send; it reloads when it reconnects
                    self.disconnect(user_id, line)


hub = Hub()
