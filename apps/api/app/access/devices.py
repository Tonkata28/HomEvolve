"""Provision a controller from a trusted terminal, never from a resident-facing endpoint.

python -m app.access.devices add ENTRANCE_UUID --name "Главен вход"
python -m app.access.devices rotate DEVICE_UUID
python -m app.access.devices revoke DEVICE_UUID
"""

import argparse
import json
import uuid

from sqlalchemy import select

from app.access.device_security import derive_key
from app.access.models import AccessDevice
from app.auth.models import User
from app.buildings.models import Building, Entrance
from app.db import get_session_factory, utcnow


def main() -> None:
    parser = argparse.ArgumentParser(description="Provision an ESP32 controller (trusted operator only)")
    parser.add_argument("action", choices=["list", "add", "rotate", "revoke", "restrict"])
    parser.add_argument(
        "id", type=uuid.UUID, nargs="?", help="Entrance ID for add; device ID for rotate/revoke"
    )
    parser.add_argument("--name", default="Главен вход")
    parser.add_argument("--user-email", help="Only this existing user may operate the controller (restrict)")
    args = parser.parse_args()
    if args.action == "restrict" and not args.user_email:
        parser.error("restrict requires --user-email")
    if args.action != "list" and args.id is None:
        parser.error("An entrance/device UUID is required")
    with get_session_factory()() as db:
        if args.action == "list":
            rows = db.execute(
                select(Building.name, Entrance.name, Entrance.id, AccessDevice)
                .select_from(Entrance)
                .join(Building)
                .outerjoin(
                    AccessDevice,
                    (AccessDevice.entrance_id == Entrance.id) & AccessDevice.revoked_at.is_(None),
                )
                .where(Building.deleted_at.is_(None))
                .order_by(Building.name, Entrance.sort_order)
            )
            for building, entrance, entrance_id, device in rows:
                print(
                    json.dumps(
                        {
                            "building": building,
                            "entrance": entrance,
                            "entranceId": str(entrance_id),
                            "deviceId": str(device.id) if device else None,
                            "keyVersion": device.key_version if device else None,
                            "allowedUserId": str(device.allowed_user_id)
                            if device and device.allowed_user_id
                            else None,
                        },
                        ensure_ascii=False,
                    )
                )
            return
        if args.action == "add":
            if db.get(Entrance, args.id) is None:
                parser.error("Unknown entrance")
            if db.scalar(
                select(AccessDevice.id).where(
                    AccessDevice.entrance_id == args.id, AccessDevice.revoked_at.is_(None)
                )
            ):
                parser.error("This entrance already has a controller; rotate its key instead")
            device = AccessDevice(entrance_id=args.id, name=args.name)
            db.add(device)
            db.flush()
        else:
            device = db.get(AccessDevice, args.id)
            if device is None or device.revoked_at is not None:
                parser.error("Unknown or revoked controller")
            if args.action == "revoke":
                device.revoked_at = utcnow()
                db.commit()
                print("Controller revoked. Its old credentials no longer work.")
                return
            if args.action == "restrict":
                user = db.scalar(select(User).where(User.email == args.user_email.strip().lower()))
                if user is None:
                    parser.error("Unknown user")
                device.allowed_user_id = user.id
                db.commit()
                print("Controller restricted to the selected user; normal entrance rights still apply.")
                return
            device.key_version += 1
        # Validate master configuration before committing provisioning or rotation.
        key = derive_key(device.id, device.key_version)
        db.commit()
        print("Save these credentials in firmware/esp32/include/secrets.h; do not commit or share them.")
        print(json.dumps({"deviceId": str(device.id), "key": key}, indent=2))


if __name__ == "__main__":
    main()
