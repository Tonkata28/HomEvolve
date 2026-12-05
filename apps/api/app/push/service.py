"""The account's push settings and its devices. Sending is in sender.py."""

import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.db import utcnow
from app.push import sender
from app.push.models import PushPreference, PushSubscription
from app.push.schemas import PushConfig, PushPreferences, SubscriptionIn


def config() -> PushConfig:
    return PushConfig(web_public_key=sender.web_public_key(), android=sender.android_enabled())


def get_preferences(db: DbSession, user: User) -> PushPreferences:
    record = db.get(PushPreference, user.id)
    # No row yet means the defaults: everything on.
    return PushPreferences.model_validate(record.settings if record else {})


def save_preferences(db: DbSession, user: User, data: PushPreferences) -> PushPreferences:
    record = db.get(PushPreference, user.id, with_for_update=True)
    if record is None:
        record = PushPreference(user_id=user.id, settings={})
        db.add(record)
    record.settings = data.model_dump(by_alias=True)
    db.commit()
    return data


def subscribe(db: DbSession, user: User, data: SubscriptionIn) -> None:
    """Saves this device for the account. A device used by another account before moves over."""
    keys = data.keys.model_dump() if data.keys else None
    found = db.scalar(select(PushSubscription).where(PushSubscription.address == data.address))
    if found is None:
        db.add(
            PushSubscription(
                id=uuid.uuid4(),
                user_id=user.id,
                platform=data.platform,
                address=data.address,
                keys=keys,
                last_seen_at=utcnow(),
            )
        )
    else:
        found.user_id = user.id
        found.platform = data.platform
        found.keys = keys
        found.last_seen_at = utcnow()
    db.commit()


def unsubscribe(db: DbSession, user: User, address: str) -> None:
    """Forgets this device (push switched off, or signing out). Only the person's own."""
    db.execute(
        delete(PushSubscription).where(
            PushSubscription.address == address, PushSubscription.user_id == user.id
        )
    )
    db.commit()
