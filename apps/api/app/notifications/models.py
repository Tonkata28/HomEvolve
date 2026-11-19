"""One notification for one person. The text is made by the app from `kind` and `params`."""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.auth.models import Timestamp
from app.buildings.models import _created_at, _uuid_pk
from app.db import Base


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("notifications_user_created_idx", "user_id", "created_at"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    building_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("buildings.id", ondelete="CASCADE")
    )
    # A plain string, not a database enum: a new kind needs no migration.
    kind: Mapped[str] = mapped_column(String)
    # What the text needs (a question, an amount, a date) and what tapping opens (ids).
    params: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _created_at()
    read_at: Mapped[datetime | None] = mapped_column(Timestamp)
