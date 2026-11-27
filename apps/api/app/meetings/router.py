"""HTTP endpoints of meetings and the protocol assistant. Each one only calls the service."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session as DbSession

from app.auth.router import CurrentUser
from app.db import get_db
from app.meetings import service
from app.meetings.schemas import AiSuggestionsOut, IntentionIn, MeetingIn, MeetingOut, ProtocolIn, ProtocolOut

router = APIRouter(tags=["meetings"])

Db = Annotated[DbSession, Depends(get_db)]


def _file(content: bytes, media: str, name: str) -> Response:
    return Response(
        content,
        media_type=media,
        headers={"Content-Disposition": f'inline; filename="{name}"', "Cache-Control": "private, no-store"},
    )


@router.get("/buildings/{building_id}/meetings")
def meetings(building_id: uuid.UUID, user: CurrentUser, db: Db) -> list[MeetingOut]:
    return service.meetings(db, user, building_id)


@router.post("/buildings/{building_id}/meetings", status_code=201)
def plan(building_id: uuid.UUID, body: MeetingIn, user: CurrentUser, db: Db) -> MeetingOut:
    return service.plan(db, user, building_id, body)


@router.put("/meetings/{meeting_id}/intention")
def intend(meeting_id: uuid.UUID, body: IntentionIn, user: CurrentUser, db: Db) -> MeetingOut:
    return service.intend(db, user, meeting_id, body.going)


@router.post("/meetings/{meeting_id}/cancel")
def cancel(meeting_id: uuid.UUID, user: CurrentUser, db: Db) -> MeetingOut:
    return service.cancel(db, user, meeting_id)


@router.get("/meetings/{meeting_id}/protocol")
def protocol(meeting_id: uuid.UUID, user: CurrentUser, db: Db) -> ProtocolOut:
    return service.protocol(db, user, meeting_id)


@router.put("/meetings/{meeting_id}/protocol")
def save_protocol(meeting_id: uuid.UUID, body: ProtocolIn, user: CurrentUser, db: Db) -> ProtocolOut:
    return service.save_protocol(db, user, meeting_id, body)


@router.post("/meetings/{meeting_id}/protocol/ai-suggestions")
def ai_suggestions(meeting_id: uuid.UUID, body: ProtocolIn, user: CurrentUser, db: Db) -> AiSuggestionsOut:
    """Reworded texts for the draft in the form (not the saved one). Only the manager."""
    return service.ai_suggestions(db, user, meeting_id, body)


@router.post("/meetings/{meeting_id}/protocol/publish")
def publish(meeting_id: uuid.UUID, user: CurrentUser, db: Db) -> ProtocolOut:
    return service.publish(db, user, meeting_id)


@router.get("/meetings/{meeting_id}/protocol.{kind}")
def protocol_file(meeting_id: uuid.UUID, kind: Literal["docx", "pdf"], user: CurrentUser, db: Db) -> Response:
    return _file(*service.protocol_file(db, user, meeting_id, kind))


@router.get("/meetings/{meeting_id}/invitation.pdf")
def invitation(meeting_id: uuid.UUID, user: CurrentUser, db: Db) -> Response:
    return _file(*service.invitation_file(db, user, meeting_id))
