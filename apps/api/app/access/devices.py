"""Registering controllers and issuing their keys, from the terminal.

    uv run python -m app.access.devices list
    uv run python -m app.access.devices add <entrance id> "Главен вход"
    uv run python -m app.access.devices key <device id>

`add` and `key` print the new secret key once. Copy it into the ESP32's secrets.h right away:
only its SHA-256 is stored, so it cannot be shown again. `key` replaces the old key, which stops
working at once (use it when a key may have leaked, or when it was lost).
"""

import argparse
import uuid

from sqlalchemy import select

from app.access.models import AccessDevice
from app.auth.tokens import random_token, sha256
from app.buildings.models import Entrance
from app.db import get_session_factory


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.access.devices")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="the working controllers and their entrances")
    add = commands.add_parser("add", help="a new controller on an entrance, with its key")
    add.add_argument("entrance_id", type=uuid.UUID)
    add.add_argument("name", help='shown in the app, e.g. "Главен вход"')
    key = commands.add_parser("key", help="a new key for a controller (the old one stops working)")
    key.add_argument("device_id", type=uuid.UUID)
    args = parser.parse_args()

    with get_session_factory()() as db:
        if args.command == "list":
            rows = db.execute(
                select(AccessDevice, Entrance)
                .join(Entrance, Entrance.id == AccessDevice.entrance_id)
                .where(AccessDevice.revoked_at.is_(None))
            )
            for device, entrance in rows:
                has_key = "key issued" if device.key_hash else "NO KEY"
                print(f"{device.id}  {device.name}  (entrance {entrance.name}, {entrance.id})  {has_key}")
            return

        if args.command == "add":
            if db.get(Entrance, args.entrance_id) is None:
                raise SystemExit("No such entrance")
            taken = db.scalar(
                select(AccessDevice).where(
                    AccessDevice.entrance_id == args.entrance_id, AccessDevice.revoked_at.is_(None)
                )
            )
            if taken is not None:
                raise SystemExit(f"This entrance already has a controller ({taken.id}); use `key` for it")
            device = AccessDevice(entrance_id=args.entrance_id, name=args.name)
            db.add(device)
        else:
            device = db.get(AccessDevice, args.device_id)
            if device is None or device.revoked_at is not None:
                raise SystemExit("No such working controller")

        secret = random_token()
        device.key_hash = sha256(secret)
        db.commit()

    print(f"Device id: {device.id}")
    print(f"Key:       {secret}")
    print("Copy both into the ESP32's secrets.h now. The key is not stored and cannot be shown again.")


if __name__ == "__main__":
    main()
