"""HTTP endpoints of the chat and contacts, and the WebSocket for real time."""

import asyncio
import json
import time
import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session as DbSession

from app.auth import sessions
from app.auth.router import CurrentUser
from app.chat import service
from app.chat.schemas import (
    AnnouncementIn,
    AttachmentIn,
    AttachmentOut,
    ContactFiltersOut,
    ContactOut,
    ConversationDetailOut,
    ConversationOut,
    DirectMessageOut,
    DirectOut,
    GroupIn,
    GroupPhotoIn,
    MessageEditIn,
    MessageIn,
    MessageOut,
    PinIn,
    ReactionIn,
    SearchHitOut,
    SharingIn,
    SharingOut,
    StateIn,
)
from app.db import get_db, get_session_factory
from app.errors import ApiError
from app.realtime import hub

router = APIRouter(tags=["chat"])

Db = Annotated[DbSession, Depends(get_db)]


@router.get("/buildings/{building_id}/chat")
def conversations(building_id: uuid.UUID, user: CurrentUser, db: Db) -> list[ConversationOut]:
    return service.conversations(db, user, building_id)


@router.get("/chat/conversations/{conversation_id}")
def conversation(conversation_id: uuid.UUID, user: CurrentUser, db: Db) -> ConversationDetailOut:
    return service.conversation(db, user, conversation_id)


@router.get("/chat/conversations/{conversation_id}/messages")
def messages(
    conversation_id: uuid.UUID,
    user: CurrentUser,
    db: Db,
    before: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[MessageOut]:
    return service.messages(db, user, conversation_id, before, limit)


@router.post("/chat/conversations/{conversation_id}/messages", status_code=201)
def send(conversation_id: uuid.UUID, body: MessageIn, user: CurrentUser, db: Db) -> MessageOut:
    return service.send(db, user, conversation_id, body)


@router.post("/chat/conversations/{conversation_id}/read", status_code=204)
def read(conversation_id: uuid.UUID, user: CurrentUser, db: Db) -> None:
    service.mark_read(db, user, conversation_id)


@router.patch("/chat/conversations/{conversation_id}/state")
def state(conversation_id: uuid.UUID, body: StateIn, user: CurrentUser, db: Db) -> ConversationOut:
    return service.update_state(db, user, conversation_id, body)


@router.put("/chat/conversations/{conversation_id}/photo")
def set_group_photo(
    conversation_id: uuid.UUID, body: GroupPhotoIn, user: CurrentUser, db: Db
) -> ConversationOut:
    return service.set_group_photo(db, user, conversation_id, body.photo_id)


@router.post("/chat/conversations/{conversation_id}/clear", status_code=204)
def clear(conversation_id: uuid.UUID, user: CurrentUser, db: Db) -> None:
    service.clear(db, user, conversation_id)


@router.post("/chat/conversations/{conversation_id}/leave", status_code=204)
def leave(conversation_id: uuid.UUID, user: CurrentUser, db: Db) -> None:
    service.leave(db, user, conversation_id)


@router.get("/chat/conversations/{conversation_id}/search")
def search(conversation_id: uuid.UUID, q: str, user: CurrentUser, db: Db) -> list[SearchHitOut]:
    return service.search(db, user, conversation_id, q)


@router.get("/chat/conversations/{conversation_id}/attachments")
def conversation_attachments(conversation_id: uuid.UUID, user: CurrentUser, db: Db) -> list[AttachmentOut]:
    return service.attachments(db, user, conversation_id)


@router.get("/buildings/{building_id}/chat/direct/{user_id}")
def direct(building_id: uuid.UUID, user_id: uuid.UUID, user: CurrentUser, db: Db) -> DirectOut:
    return service.direct(db, user, building_id, user_id)


@router.post("/buildings/{building_id}/chat/direct/{user_id}/messages", status_code=201)
def send_direct(
    building_id: uuid.UUID, user_id: uuid.UUID, body: MessageIn, user: CurrentUser, db: Db
) -> DirectMessageOut:
    return service.send_direct(db, user, building_id, user_id, body)


@router.post("/buildings/{building_id}/chat/groups", status_code=201)
def create_group(building_id: uuid.UUID, body: GroupIn, user: CurrentUser, db: Db) -> ConversationOut:
    return service.create_group(db, user, building_id, body)


@router.post("/buildings/{building_id}/chat/attachments", status_code=201)
def upload(building_id: uuid.UUID, body: AttachmentIn, user: CurrentUser, db: Db) -> AttachmentOut:
    return service.upload(db, user, building_id, body)


@router.get("/chat/attachments/{attachment_id}")
def attachment(attachment_id: uuid.UUID, user: CurrentUser, db: Db) -> Response:
    file = service.attachment_file(db, user, attachment_id)
    return Response(
        file.data,
        media_type=file.content_type,
        headers={"Content-Disposition": "inline", "Cache-Control": "private, max-age=86400"},
    )


@router.get("/buildings/{building_id}/contacts")
def contacts(
    building_id: uuid.UUID,
    user: CurrentUser,
    db: Db,
    q: str | None = None,
    entrance: str | None = None,
    floor: int | None = None,
    unit: str | None = None,
) -> list[ContactOut]:
    return service.contacts(db, user, building_id, q, entrance, floor, unit)


@router.get("/buildings/{building_id}/contacts/filters")
def contact_filters(building_id: uuid.UUID, user: CurrentUser, db: Db) -> ContactFiltersOut:
    return service.contact_filters(db, user, building_id)


@router.put("/chat/blocks/{user_id}", status_code=204)
def block(user_id: uuid.UUID, user: CurrentUser, db: Db) -> None:
    service.block(db, user, user_id, True)


@router.delete("/chat/blocks/{user_id}", status_code=204)
def unblock(user_id: uuid.UUID, user: CurrentUser, db: Db) -> None:
    service.block(db, user, user_id, False)


@router.post("/buildings/{building_id}/announcements", status_code=201)
def announce(building_id: uuid.UUID, body: AnnouncementIn, user: CurrentUser, db: Db) -> MessageOut:
    return service.post_announcement(db, user, building_id, body.text)


@router.post("/chat/messages/{message_id}/hide")
def hide_message(message_id: uuid.UUID, user: CurrentUser, db: Db) -> MessageOut:
    return service.hide_message(db, user, message_id)


@router.delete("/chat/messages/{message_id}")
def delete_message(message_id: uuid.UUID, user: CurrentUser, db: Db) -> MessageOut:
    return service.delete_message(db, user, message_id)


@router.patch("/chat/messages/{message_id}")
def edit_message(message_id: uuid.UUID, body: MessageEditIn, user: CurrentUser, db: Db) -> MessageOut:
    return service.edit_message(db, user, message_id, body)


@router.put("/chat/messages/{message_id}/reaction")
def react(message_id: uuid.UUID, body: ReactionIn, user: CurrentUser, db: Db) -> MessageOut:
    return service.react(db, user, message_id, body)


@router.put("/chat/conversations/{conversation_id}/pin")
def pin_message(conversation_id: uuid.UUID, body: PinIn, user: CurrentUser, db: Db) -> ConversationDetailOut:
    return service.pin_message(db, user, conversation_id, body)


@router.get("/profile/sharing")
def sharing(user: CurrentUser, db: Db) -> SharingOut:
    return service.sharing(db, user)


@router.put("/profile/sharing")
def set_sharing(body: SharingIn, user: CurrentUser, db: Db) -> SharingOut:
    return service.set_sharing(db, user, body)


def _user_for(token: str) -> uuid.UUID:
    with get_session_factory()() as db:
        return sessions.authenticate(db, token).id


@router.websocket("/ws")
async def realtime(line: WebSocket) -> None:
    """The open line. The first message must be {"type": "auth", "token": <access token>}.

    The token travels inside the line, not in the address, so it never lands in server logs.
    `async` because the server waits on many open lines at once without a thread for each.
    """
    await line.accept()
    try:
        first = await asyncio.wait_for(line.receive_json(), timeout=10)
        if first.get("type") != "auth" or not isinstance(first.get("token"), str):
            raise ValueError("expected auth")
        # The database check is ordinary blocking code, so it runs in a worker thread.
        user_id = await run_in_threadpool(_user_for, first["token"])
    except (TimeoutError, ValueError, ApiError, WebSocketDisconnect):
        await line.close(code=4401)
        return
    hub.connect(user_id, line)
    typing = _Typing(user_id)
    try:
        await line.send_json({"type": "ready"})
        while True:
            # The app pings now and then, and says {"type": "typing", "conversationId": …} while
            # someone writes; nothing else comes this way.
            await typing.heard(await line.receive_text())
    except WebSocketDisconnect:
        pass
    finally:
        hub.disconnect(user_id, line)


def _typing_audience(user_id: uuid.UUID, conversation_id: uuid.UUID):
    with get_session_factory()() as db:
        return service.typing_audience(db, user_id, conversation_id)


class _Typing:
    """„<име> пише…“: passed on to the other members of a conversation I may write in.

    The app says it at most every few seconds while the field changes; the others show it for a
    few seconds. Who may hear it is looked up once a minute per conversation, not on every key.
    """

    CHECK_EVERY = 60.0
    AT_MOST_EVERY = 2.0

    def __init__(self, user_id: uuid.UUID) -> None:
        self.user_id = user_id
        self.audience: dict[uuid.UUID, tuple[float, tuple[set[uuid.UUID], str] | None]] = {}
        self.last_sent: dict[uuid.UUID, float] = {}

    async def heard(self, text: str) -> None:
        if not text.startswith("{"):
            return  # a ping
        try:
            said = json.loads(text)
            conversation_id = uuid.UUID(str(said["conversationId"]))
        except (ValueError, KeyError, TypeError):
            return
        if said.get("type") != "typing":
            return
        now = time.monotonic()
        if now - self.last_sent.get(conversation_id, -1e9) < self.AT_MOST_EVERY:
            return
        checked = self.audience.get(conversation_id)
        if checked is None or now - checked[0] > self.CHECK_EVERY:
            found = await run_in_threadpool(_typing_audience, self.user_id, conversation_id)
            checked = self.audience[conversation_id] = (now, found)
        if checked[1] is None:
            return
        people, name = checked[1]
        self.last_sent[conversation_id] = now
        hub.publish(
            people,
            {
                "type": "typing",
                "conversationId": str(conversation_id),
                "userId": str(self.user_id),
                "name": name,
            },
        )
