"""Request and response shapes of signals and polls."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field, field_validator
from pydantic_core import PydanticCustomError

from app.auth.schemas import CamelModel
from app.community.models import IssueEventKind, IssueStatus, WithdrawalStatus

WITHDRAWAL_MIN = 10  # ISSUE02: at least 10 characters after trimming


class IssueIn(CamelModel):
    title: str = Field(min_length=3, max_length=80)
    description: str = Field(min_length=5, max_length=1000)
    entrance: str | None = Field(default=None, max_length=10)
    floor: int | None = Field(default=None, ge=-5, le=200)
    photo_id: uuid.UUID | None = None


class StatusIn(CamelModel):
    status: Literal["IN_PROGRESS", "RESOLVED"]
    note: str | None = Field(default=None, max_length=500)


class NoteIn(CamelModel):
    text: str = Field(min_length=2, max_length=500)


class WithdrawalIn(CamelModel):
    reason: str = Field(max_length=500)

    @field_validator("reason")
    @classmethod
    def long_enough(cls, value: str) -> str:
        value = value.strip()
        if len(value) < WITHDRAWAL_MIN:
            raise PydanticCustomError("invalid", f"Основанието трябва да е поне {WITHDRAWAL_MIN} символа")
        return value


class WithdrawalOut(CamelModel):
    id: uuid.UUID
    issue_id: uuid.UUID
    issue_title: str
    requester_name: str
    reason: str
    status: WithdrawalStatus
    confirmations: int
    created_at: datetime


class IssueEventOut(CamelModel):
    kind: IssueEventKind
    status: IssueStatus | None
    text: str | None
    user_name: str
    created_at: datetime


class IssueOut(CamelModel):
    id: uuid.UUID
    title: str
    description: str
    status: IssueStatus
    entrance: str | None
    floor: int | None
    author_name: str
    mine: bool
    photo_id: uuid.UUID | None
    last_update: str | None
    confirmations: int
    confirmed_by_me: bool
    withdrawal: WithdrawalStatus | None  # my latest request, for the author only
    can_confirm: bool
    can_withdraw: bool
    can_manage: bool
    created_at: datetime
    updated_at: datetime
    history: list[IssueEventOut]


class PollSummaryOut(CamelModel):
    id: uuid.UUID
    question: str
    voted_units: int
    total_units: int
    closes_at: datetime


class ProtocolDueOut(CamelModel):
    meeting_id: uuid.UUID
    kind: str
    starts_at: datetime
    draft: bool  # a draft exists but is not published yet


class SummaryOut(CamelModel):
    """„Управление на общността“ (Figma 685:2390): what waits for the manager."""

    new_issues: int
    issues_in_progress: int
    withdrawals: int
    polls: list[PollSummaryOut]
    protocols: list[ProtocolDueOut]
    building_chat_id: uuid.UUID
    building_chat_members: int


class PollIn(CamelModel):
    condominium_id: uuid.UUID | None = None
    # Short enough to fit two lines on the home screen card; the details go in the answers.
    question: str = Field(min_length=5, max_length=120)
    options: list[str] = Field(min_length=2, max_length=6)
    days: int = Field(ge=1, le=60)

    @field_validator("options")
    @classmethod
    def clean(cls, value: list[str]) -> list[str]:
        options = [o.strip() for o in value]
        if any(not o or len(o) > 100 for o in options):
            raise PydanticCustomError("invalid", "Всеки отговор е между 1 и 100 символа")
        if len({o.lower() for o in options}) != len(options):
            raise PydanticCustomError("invalid", "Отговорите трябва да са различни")
        return options


class VoteIn(CamelModel):
    option_id: uuid.UUID


class PollOptionOut(CamelModel):
    id: uuid.UUID
    text: str
    votes: int | None  # hidden until I voted or the poll closed, so early results do not sway anyone


class PollOut(CamelModel):
    id: uuid.UUID
    question: str
    options: list[PollOptionOut]
    closes_at: datetime
    closed: bool
    voted_units: int
    total_units: int
    my_units: int  # apartments I can vote for
    my_option_id: uuid.UUID | None
    can_vote: bool
    can_manage: bool
    created_by_name: str
    created_at: datetime
