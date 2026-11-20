"""Response shapes of the bell."""

import uuid
from datetime import datetime

from app.auth.schemas import CamelModel


class NotificationOut(CamelModel):
    id: uuid.UUID
    building_id: uuid.UUID
    building_name: str
    kind: str
    params: dict
    created_at: datetime
    read: bool


class NotificationsOut(CamelModel):
    items: list[NotificationOut]
    unread: int
