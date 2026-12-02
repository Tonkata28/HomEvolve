import uuid
from datetime import datetime
from typing import Literal

from app.auth.schemas import CamelModel
from app.meetings.models import MeetingKind

UpdateKind = Literal["DUE", "POLL", "MEETING", "ANNOUNCEMENT"]


class UpdateOut(CamelModel):
    """One row of „Актуално“. Only the fields of its kind are filled; the app words them."""

    kind: UpdateKind
    building_id: uuid.UUID
    building_name: str
    # DUE: what I owe in this building, and whether some of it is already late.
    amount_cents: int | None = None
    overdue: bool = False
    # POLL: the question; ANNOUNCEMENT: the text of the announcement.
    text: str | None = None
    # MEETING: which meeting and when (UTC); POLL: when voting closes; ANNOUNCEMENT: when it was posted.
    meeting_kind: MeetingKind | None = None
    at: datetime | None = None
    # ANNOUNCEMENT: the building chat it was posted in, so a tap opens it.
    conversation_id: uuid.UUID | None = None
