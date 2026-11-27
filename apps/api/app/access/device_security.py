"""Shared wire format and versioned keys. No device secret is stored in the database."""

import hashlib
import hmac
import uuid
from datetime import UTC, datetime

from sqlalchemy import select

from app.access.models import AccessDevice
from app.buildings.models import Building, Entrance
from app.config import get_settings
from app.db import get_session_factory


def derive_key(device_id: uuid.UUID, version: int) -> str:
    master = get_settings().device_master_key.get_secret_value()
    if not master:
        raise ValueError("Device connections are disabled: configure DEVICE_MASTER_KEY")
    message = f"homevolve-device-v1|{device_id}|{version}"
    return hmac.new(master.encode(), message.encode(), hashlib.sha256).hexdigest()


def active_version(device_id: uuid.UUID) -> int | None:
    with get_session_factory()() as db:
        return db.scalar(
            select(AccessDevice.key_version)
            .join(Entrance)
            .join(Building)
            .where(
                AccessDevice.id == device_id, AccessDevice.revoked_at.is_(None), Building.deleted_at.is_(None)
            )
        )


def authenticate(device_id: uuid.UUID, key: str) -> tuple[str, int] | None:
    version = active_version(device_id)
    if version is None:
        return None
    expected = derive_key(device_id, version)
    return (expected, version) if hmac.compare_digest(key, expected) else None


def command(
    device_id: uuid.UUID, connection_id: str, request_id: uuid.UUID, expires_at: datetime, key: str
) -> dict:
    expires_seconds = int(expires_at.replace(tzinfo=UTC).timestamp())
    message = f"v2|{device_id}|{connection_id}|{request_id}|unlock|{expires_seconds}"
    return {
        "type": "unlock",
        "connection_id": connection_id,
        "request_id": str(request_id),
        "expires_at": expires_seconds,
        "signature": hmac.new(key.encode(), message.encode(), hashlib.sha256).hexdigest(),
    }
