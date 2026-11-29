"""Request and response shapes of meetings and the protocol assistant."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_core import PydanticCustomError

from app.auth.schemas import CamelModel
from app.meetings.models import MeetingFormat, MeetingKind, ProtocolStatus

Result = Literal["ACCEPTED", "REJECTED", "POSTPONED", "NO_DECISION"]


def _fail(message: str) -> PydanticCustomError:
    return PydanticCustomError("invalid", message)


class MeetingIn(CamelModel):
    condominium_id: uuid.UUID | None = None
    kind: MeetingKind
    starts_at: datetime
    place: str = Field(min_length=2, max_length=160)
    format: MeetingFormat
    online_url: str | None = Field(default=None, max_length=300)
    internal_video: bool = False
    chair: str | None = Field(default=None, max_length=120)
    secretary: str | None = Field(default=None, max_length=120)
    agenda: list[str] = Field(min_length=1, max_length=15)

    @field_validator("agenda")
    @classmethod
    def clean_agenda(cls, value: list[str]) -> list[str]:
        items = [v.strip() for v in value]
        if any(len(i) < 2 or len(i) > 200 for i in items):
            raise _fail("Всяка точка от дневния ред е между 2 и 200 символа")
        return items

    @field_validator("online_url")
    @classmethod
    def https_only(cls, value: str | None) -> str | None:
        value = (value or "").strip() or None
        if value and not value.startswith("https://"):
            raise _fail("Връзката за онлайн участие трябва да започва с https://")
        return value

    @model_validator(mode="after")
    def link_when_online(self) -> "MeetingIn":
        if self.internal_video and (self.format == MeetingFormat.IN_PERSON or self.online_url):
            raise _fail("Избери онлайн събрание в HomEvolve или външна връзка")
        if self.format != MeetingFormat.IN_PERSON and not self.online_url and not self.internal_video:
            raise _fail("Добави връзка за онлайн участие")
        return self


class IntentionIn(CamelModel):
    going: bool


Majority = Literal["ALL_100", "MIN_75", "MIN_51", "OVER_50_ALL", "OVER_50_PRESENT"]
Vote = Literal["FOR", "AGAINST", "ABSTAIN"]


class AttendanceIn(CamelModel):
    """A unit represented at the meeting (ЗУЕС чл. 16, ал. 5): by its owner, a proxy, or online."""

    unit_id: uuid.UUID
    mode: Literal["IN_PERSON", "PROXY", "ONLINE"]


class ProtocolItemIn(CamelModel):
    """The answers for one agenda item (MEET03: discussed? proposal? voted?)."""

    agenda_item_id: uuid.UUID
    discussed: bool
    summary: str | None = Field(default=None, max_length=2000)
    proposal: str | None = Field(default=None, max_length=1000)
    voted: bool = False
    votes_for: int | None = Field(default=None, ge=0, le=100000)
    votes_against: int | None = Field(default=None, ge=0, le=100000)
    votes_abstain: int | None = Field(default=None, ge=0, le=100000)
    result: Result
    follow_up: str | None = Field(default=None, max_length=1000)
    # By ideal parts (ЗУЕС чл. 17): which majority this decision needs, and how each unit voted.
    majority: Majority = "OVER_50_PRESENT"
    unit_votes: dict[str, Vote] = {}

    @model_validator(mode="after")
    def consistent(self) -> "ProtocolItemIn":
        """MEET04: a decision exists only if a proposal was voted on. Nothing is made up."""
        has_proposal = bool((self.proposal or "").strip())
        if self.voted and not (self.discussed and has_proposal):
            raise _fail("Гласуване има само по обсъдено предложение")
        if self.voted:
            if None in (self.votes_for, self.votes_against, self.votes_abstain):
                raise _fail("Въведи гласовете „за“, „против“ и „въздържали се“")
            if self.result not in ("ACCEPTED", "REJECTED"):
                raise _fail("След гласуване предложението е прието или не е прието")
        elif self.result in ("ACCEPTED", "REJECTED"):
            raise _fail("Без гласуване няма прието или отхвърлено решение")
        return self


class ProtocolIn(CamelModel):
    chair: str = Field(min_length=2, max_length=120)
    secretary: str = Field(min_length=2, max_length=120)
    present: int = Field(ge=0, le=100000)  # people in the room (or online)
    represented_units: int = Field(ge=0, le=100000)
    proxies: bool
    proxies_count: int = Field(default=0, ge=0, le=100000)
    proxies_note: str | None = Field(default=None, max_length=500)
    notes: str | None = Field(default=None, max_length=2000)
    items: list[ProtocolItemIn]
    # Optional: the units represented, for the quorum by ideal parts (чл. 15).
    attendance: list[AttendanceIn] = []
    round: Literal["FIRST", "AFTER_HOUR", "NEXT_DAY"] = "FIRST"


class AgendaItemOut(CamelModel):
    id: uuid.UUID
    title: str


class DecisionOut(CamelModel):
    title: str
    result: Result
    text: str | None
    follow_up: str | None


class ProtocolInfoOut(CamelModel):
    status: ProtocolStatus
    version: int
    author_name: str
    updated_at: datetime
    published_at: datetime | None


class MeetingOut(CamelModel):
    id: uuid.UUID
    condominium_id: uuid.UUID
    kind: MeetingKind
    starts_at: datetime
    place: str
    format: MeetingFormat
    online_url: str | None
    internal_video: bool
    room_ended_at: datetime | None
    chair: str | None
    secretary: str | None
    agenda: list[AgendaItemOut]
    cancelled: bool
    past: bool
    upcoming: bool
    my_intention: bool | None
    going: int
    not_going: int
    protocol: ProtocolInfoOut | None
    decisions: list[DecisionOut]  # only from a published protocol (MEET09)
    can_manage: bool
    can_intend: bool


class MeetingUnitOut(CamelModel):
    id: uuid.UUID
    number: str
    entrance: str
    ideal_parts: float | None


class ProtocolOut(CamelModel):
    meeting: MeetingOut
    info: ProtocolInfoOut | None
    answers: ProtocolIn | None
    total_units: int
    units: list[MeetingUnitOut] = []  # for the manager's attendance list
    dominant_owner: bool = False  # one owner holds over 51 %: the quorum is 75 % (чл. 15, ал. 4)


class AiSuggestionOut(CamelModel):
    """One reworded text. The manager accepts or ignores it; nothing is saved by the server."""

    field: Literal["summary", "proposal", "followUp", "notes"]
    agenda_item_id: uuid.UUID | None  # None for the general notes
    original: str
    suggestion: str


class AiSuggestionsOut(CamelModel):
    suggestions: list[AiSuggestionOut]
    dropped: int  # suggestions that failed the checks (an invented number, a decision...)
