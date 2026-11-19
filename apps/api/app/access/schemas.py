"""Request and response shapes of the access module."""

import uuid
from datetime import datetime
from typing import Literal

from app.access.models import UnlockReason, UnlockStatus
from app.auth.schemas import CamelModel

# Why the person may open the entrance: through a unit they own or live in, or as its manager.
Relation = Literal["OWNER", "TENANT", "RESIDENT", "MANAGER"]


class EntranceAccessOut(CamelModel):
    entrance_id: uuid.UUID
    entrance: str  # "А"
    device_name: str | None  # None: there is no controller on this entrance yet
    online: bool
    relation: Relation
    unit: str | None  # the apartment behind the relation; None for a manager


class AccessOut(CamelModel):
    building_name: str
    entrances: list[EntranceAccessOut]


class UnlockIn(CamelModel):
    # Made by the app for every press. Sending the same one again never opens the door twice.
    client_id: uuid.UUID


class UnlockOut(CamelModel):
    id: uuid.UUID
    entrance_id: uuid.UUID
    status: UnlockStatus
    reason: UnlockReason | None
    created_at: datetime
    expires_at: datetime | None
    finished_at: datetime | None
