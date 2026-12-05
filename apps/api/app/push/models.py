"""Where push goes (one row per browser or phone) and which kinds a person wants as push."""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.auth.models import Timestamp
from app.buildings.models import _created_at, _uuid_pk
from app.db import Base


class PushSubscription(Base):
    __tablename__ = "push_subscriptions"

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # "web" (a browser's push service address) or "android" (a Firebase registration token).
    platform: Mapped[str] = mapped_column(String(10))
    # The browser's endpoint URL or the phone's token; one device belongs to one account at a time.
    address: Mapped[str] = mapped_column(String, unique=True)
    # Web Push only: the browser's public key and secret (p256dh, auth) that encrypt the message.
    keys: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _created_at()
    last_seen_at: Mapped[datetime | None] = mapped_column(Timestamp)


class PushPreference(Base):
    """No row means everything on."""

    __tablename__ = "push_preferences"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    settings: Mapped[dict] = mapped_column(JSONB)
