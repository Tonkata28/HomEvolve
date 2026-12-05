"""The border between the access module and the ESP32 controllers.

Everything on the other side of this border (the WebSocket endpoint the controllers connect to,
how a controller proves who it is, how the command is signed, which lines are open, the firmware)
is handled separately, in device_endpoint.py and firmware/esp32.

The access module needs exactly two things from that side, described by `DeviceLink`, and gives
back one function, `service.device_answered`, to call when a controller reports the result.
"""

import uuid
from datetime import datetime
from typing import Protocol


class DeviceLink(Protocol):
    def is_online(self, device_id: uuid.UUID) -> bool:
        """True while the controller has an open, authenticated line to the server."""
        ...

    def send_unlock(self, device_id: uuid.UUID, request_id: uuid.UUID, expires_at: datetime) -> bool:
        """Hands one unlock command to the controller and returns at once, without waiting for it.

        `request_id` is the command's identifier: the controller runs each one at most once and
        reports the result for it. `expires_at` (UTC, without time zone) is the moment after which
        the controller must refuse it. Called from ordinary request handlers, which run in worker
        threads, so the actual sending has to be handed over to the event loop (like realtime.Hub).
        Returns False when the command could not be handed over (the line is gone).
        """
        ...


class NoControllersYet:
    """Stands in until the real link exists: every entrance looks offline, nothing is sent."""

    def is_online(self, device_id: uuid.UUID) -> bool:
        return False

    def send_unlock(self, device_id: uuid.UUID, request_id: uuid.UUID, expires_at: datetime) -> bool:
        return False


# The real link replaces this object (and tests replace it with a fake controller).
links: DeviceLink = NoControllersYet()
