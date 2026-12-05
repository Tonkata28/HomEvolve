"""The building chat against the real PostgreSQL test database (CHAT01–CHAT04, CONTACTS01)."""

import base64
import uuid

import pytest
from sqlalchemy import select

from app.auth import sessions
from app.buildings.models import ManagementMode, Ownership
from app.buildings.setup import find_unit
from app.db import utcnow
from app.seed import create_building, demo_user, make_manager, make_owner, three_per_floor


def bearer(db, user):
    return {"Authorization": "Bearer " + sessions.create_session(db, user, None).access_token}


@pytest.fixture
def b(db):
    """Мария manages „Чат“; Георги owns ап. 2, Петър ап. 3, Елена ап. 4. Иван lives elsewhere."""
    condos = create_building(
        db,
        name="Чат",
        address="ул. Чат 1",
        city="София",
        mode=ManagementMode.TOGETHER,
        entrances={"А": three_per_floor(6)},
        codes={"*": "CHATTST1"},
    )
    condo = condos["А"]
    people = {
        "maria": demo_user(db, "maria.chat@example.com", "Мария Иванова"),
        "georgi": demo_user(db, "georgi.chat@example.com", "Георги Петров"),
        "petar": demo_user(db, "petar.chat@example.com", "Петър Николов"),
        "elena": demo_user(db, "elena.chat@example.com", "Елена Стоянова"),
        "ivan": demo_user(db, "ivan.chat@example.com", "Иван Външен"),
    }
    make_manager(db, people["maria"], condo)
    for name, number in (("georgi", "2"), ("petar", "3"), ("elena", "4")):
        make_owner(db, people[name], find_unit(db, condo, "А", number))
    db.commit()
    data = {name: bearer(db, user) for name, user in people.items()}
    data |= {f"{name}_id": str(user.id) for name, user in people.items()}
    data["building"] = str(condo.building_id)
    data["condo"] = condo
    return data


def chats(client, b, who):
    return client.get(f"/api/buildings/{b['building']}/chat", headers=b[who])


def say(client, b, who, conversation_id, text, client_id=None):
    body = {"clientId": str(client_id or uuid.uuid4()), "text": text}
    return client.post(f"/api/chat/conversations/{conversation_id}/messages", headers=b[who], json=body)


def first_direct(client, b, who, to, text="Здравей"):
    body = {"clientId": str(uuid.uuid4()), "text": text}
    return client.post(
        f"/api/buildings/{b['building']}/chat/direct/{b[to + '_id']}/messages", headers=b[who], json=body
    )


def test_building_chat_is_there_for_members_only(client, b):
    rows = chats(client, b, "georgi").json()
    assert [(r["kind"], r["title"]) for r in rows] == [("BUILDING", "Общ чат на сградата")]
    assert rows[0]["memberCount"] == 4
    assert chats(client, b, "ivan").status_code == 404
    general = rows[0]["id"]
    assert say(client, b, "ivan", general, "Здрасти").status_code == 404
    assert say(client, b, "maria", general, "Добре дошли!").status_code == 201
    assert chats(client, b, "georgi").json()[0]["unreadCount"] == 1
    # The building chat cannot be hidden, cleared or left (CHAT04).
    assert (
        client.patch(
            f"/api/chat/conversations/{general}/state", headers=b["georgi"], json={"hidden": True}
        ).status_code
        == 409
    )
    assert client.post(f"/api/chat/conversations/{general}/leave", headers=b["georgi"]).status_code == 409
    assert client.post(f"/api/chat/conversations/{general}/clear", headers=b["georgi"]).status_code == 409


def test_direct_chat_is_created_by_the_first_message_once(client, b):
    look = client.get(
        f"/api/buildings/{b['building']}/chat/direct/{b['petar_id']}", headers=b["georgi"]
    ).json()
    assert look["conversationId"] is None and look["contact"]["fullName"] == "Петър Николов"
    assert len(chats(client, b, "georgi").json()) == 1  # nothing saved by just opening it
    first = first_direct(client, b, "georgi", "petar").json()
    reply = first_direct(client, b, "petar", "georgi", "Здрасти").json()
    assert reply["conversationId"] == first["conversationId"]  # one chat per pair
    # The same client id twice is one message (double tap on Send).
    cid = uuid.uuid4()
    one = say(client, b, "georgi", first["conversationId"], "Веднъж", cid).json()
    two = say(client, b, "georgi", first["conversationId"], "Веднъж", cid).json()
    assert one["id"] == two["id"]
    row = next(r for r in chats(client, b, "petar").json() if r["kind"] == "DIRECT")
    assert row["title"] == "Георги Петров" and row["unreadCount"] == 1  # his own reply counts as read
    client.post(f"/api/chat/conversations/{row['id']}/read", headers=b["petar"])
    assert next(r for r in chats(client, b, "petar").json() if r["kind"] == "DIRECT")["unreadCount"] == 0
    # Somebody else cannot read it.
    assert client.get(f"/api/chat/conversations/{row['id']}/messages", headers=b["elena"]).status_code == 404


def test_groups_need_two_neighbours_and_can_be_left(client, b):
    url = f"/api/buildings/{b['building']}/chat/groups"
    assert (
        client.post(
            url, headers=b["georgi"], json={"name": "Вход А", "memberIds": [b["petar_id"]]}
        ).status_code
        == 400
    )
    outsider = {"name": "Вход А", "memberIds": [b["petar_id"], b["ivan_id"]]}
    assert client.post(url, headers=b["georgi"], json=outsider).status_code == 400
    group = client.post(
        url,
        headers=b["georgi"],
        json={"name": "Съседи · Вход А", "memberIds": [b["petar_id"], b["elena_id"]]},
    )
    assert group.status_code == 201 and group.json()["memberCount"] == 3
    gid = group.json()["id"]
    assert say(client, b, "elena", gid, "Здравейте").status_code == 201
    assert say(client, b, "maria", gid, "Аз?").status_code == 404
    hidden = client.patch(
        f"/api/chat/conversations/{gid}/state", headers=b["petar"], json={"hidden": True}
    ).json()
    assert hidden["hidden"]
    assert say(client, b, "elena", gid, "Пак").status_code == 201  # a new message brings it back
    assert not next(r for r in chats(client, b, "petar").json() if r["id"] == gid)["hidden"]
    assert client.post(f"/api/chat/conversations/{gid}/leave", headers=b["petar"]).status_code == 204
    assert client.get(f"/api/chat/conversations/{gid}/messages", headers=b["petar"]).status_code == 404
    assert (
        client.get(f"/api/chat/conversations/{gid}", headers=b["georgi"]).json()["conversation"][
            "memberCount"
        ]
        == 2
    )


def test_pin_unread_mute_and_delete_are_mine_only(client, b):
    ids = [
        first_direct(client, b, "georgi", who).json()["conversationId"] for who in ("petar", "elena", "maria")
    ]
    general = next(r["id"] for r in chats(client, b, "georgi").json() if r["kind"] == "BUILDING")
    for cid in ids:
        assert (
            client.patch(
                f"/api/chat/conversations/{cid}/state", headers=b["georgi"], json={"pinned": True}
            ).status_code
            == 200
        )
    assert (
        client.patch(
            f"/api/chat/conversations/{general}/state", headers=b["georgi"], json={"pinned": True}
        ).status_code
        == 409
    )
    assert [r["pinned"] for r in chats(client, b, "georgi").json()][:3] == [True, True, True]
    state = client.patch(
        f"/api/chat/conversations/{general}/state",
        headers=b["georgi"],
        json={"manualUnread": True, "mute": "8h"},
    ).json()
    assert state["manualUnread"] and state["muted"] and state["unreadCount"] == 0  # no invented count
    assert not next(r for r in chats(client, b, "petar").json() if r["kind"] == "BUILDING")["muted"]
    forever = client.patch(
        f"/api/chat/conversations/{general}/state", headers=b["georgi"], json={"mute": "forever"}
    ).json()
    assert forever["muted"] and forever["mutedUntil"] is None
    # "Изтрий" a direct chat: gone for me, kept for the other person.
    assert client.post(f"/api/chat/conversations/{ids[0]}/clear", headers=b["georgi"]).status_code == 204
    mine = next(r for r in chats(client, b, "georgi").json() if r["id"] == ids[0])
    assert mine["hidden"] and mine["lastMessage"] is None
    assert client.get(f"/api/chat/conversations/{ids[0]}/messages", headers=b["georgi"]).json() == []
    assert len(client.get(f"/api/chat/conversations/{ids[0]}/messages", headers=b["petar"]).json()) == 1


def test_search_and_attachments_stay_inside_the_conversation(client, b):
    cid = first_direct(client, b, "georgi", "petar", "Асансьорът пак не работи").json()["conversationId"]
    say(client, b, "petar", cid, "Обадих се на фирмата")
    hits = client.get(f"/api/chat/conversations/{cid}/search?q=асансьор", headers=b["petar"]).json()
    assert [h["text"] for h in hits] == ["Асансьорът пак не работи"]
    assert (
        client.get(f"/api/chat/conversations/{cid}/search?q=асансьор", headers=b["elena"]).status_code == 404
    )

    png = base64.b64encode(b"\x89PNG fake picture").decode()
    upload = client.post(
        f"/api/buildings/{b['building']}/chat/attachments",
        headers=b["georgi"],
        json={"filename": "врата.png", "contentType": "image/png", "data": png},
    ).json()
    assert upload["kind"] == "IMAGE"
    assert (
        client.post(
            f"/api/buildings/{b['building']}/chat/attachments",
            headers=b["georgi"],
            json={"filename": "x.exe", "contentType": "application/x-msdownload", "data": png},
        ).status_code
        == 400
    )
    attachment = client.get(f"/api/chat/attachments/{upload['id']}", headers=b["petar"])
    assert attachment.status_code == 404  # not sent yet: only the uploader sees it
    sent = client.post(
        f"/api/chat/conversations/{cid}/messages",
        headers=b["georgi"],
        json={"clientId": str(uuid.uuid4()), "attachmentId": upload["id"]},
    )
    assert sent.status_code == 201 and sent.json()["attachment"]["filename"] == "врата.png"
    assert client.get(f"/api/chat/attachments/{upload['id']}", headers=b["petar"]).content.startswith(
        b"\x89PNG"
    )
    assert client.get(f"/api/chat/attachments/{upload['id']}", headers=b["elena"]).status_code == 404
    files = client.get(f"/api/chat/conversations/{cid}/attachments", headers=b["petar"]).json()
    assert [f["id"] for f in files] == [upload["id"]]


def test_contacts_show_only_what_people_share(client, b):
    rows = client.get(f"/api/buildings/{b['building']}/contacts", headers=b["georgi"]).json()
    assert [r["fullName"] for r in rows] == ["Елена Стоянова", "Мария Иванова", "Петър Николов"]
    petar = next(r for r in rows if r["fullName"] == "Петър Николов")
    assert (
        petar["entrances"] == []
        and petar["units"] == []
        and petar["phone"] is None
        and petar["email"] is None
    )
    # Filters cannot discover a hidden apartment.
    url = f"/api/buildings/{b['building']}/contacts"
    assert client.get(f"{url}?unit=3", headers=b["georgi"]).json() == []
    sharing = {"shareEntrance": True, "shareUnit": True, "sharePhone": False, "shareEmail": True}
    assert client.put("/api/profile/sharing", headers=b["petar"], json=sharing).json()["shareUnit"]
    found = client.get(f"{url}?unit=3", headers=b["georgi"]).json()
    assert [(r["fullName"], r["units"], r["email"]) for r in found] == [
        ("Петър Николов", ["Ап. 3 · Вход А · ет. 1"], "petar.chat@example.com")
    ]
    assert client.get(f"{url}?q=пет", headers=b["georgi"]).json()[0]["fullName"] == "Петър Николов"
    filters = client.get(f"{url}/filters", headers=b["georgi"]).json()
    assert filters["entrances"] == ["А"] and filters["floors"] == [1, 2]
    assert client.get(url, headers=b["ivan"]).status_code == 404


def test_blocking_stops_direct_messages(client, b):
    cid = first_direct(client, b, "georgi", "petar").json()["conversationId"]
    assert client.put(f"/api/chat/blocks/{b['georgi_id']}", headers=b["petar"]).status_code == 204
    assert say(client, b, "georgi", cid, "Ало?").status_code == 403
    assert say(client, b, "petar", cid, "Чао").status_code == 403
    assert client.get(f"/api/chat/conversations/{cid}", headers=b["georgi"]).json()["blocked"]
    client.delete(f"/api/chat/blocks/{b['georgi_id']}", headers=b["petar"])
    assert say(client, b, "georgi", cid, "Пак ли?").status_code == 201


def test_leaving_the_building_ends_chat_access(client, db, b):
    """CHAT02: when the ownership ends, so does access to the building chat and to direct chats."""
    cid = first_direct(client, b, "georgi", "petar").json()["conversationId"]
    ownership = db.scalar(
        select(Ownership).where(Ownership.unit_id == find_unit(db, b["condo"], "А", "3").id)
    )
    ownership.ended_at = utcnow()
    db.commit()
    assert chats(client, b, "petar").status_code == 404
    assert client.get(f"/api/chat/conversations/{cid}/messages", headers=b["petar"]).status_code == 404


def test_websocket_nudges_the_other_person(client, b):
    """Real time: Петър's open app hears about Георги's message at once."""
    token = b["petar"]["Authorization"].split()[1]
    with client.websocket_connect("/api/ws") as line:
        line.send_json({"type": "auth", "token": token})
        assert line.receive_json() == {"type": "ready"}
        cid = first_direct(client, b, "georgi", "petar").json()["conversationId"]
        events = [line.receive_json(), line.receive_json()]
        assert {"type": "chat", "buildingId": b["building"], "conversationId": cid} in events
        assert {"type": "notifications"} in events


def test_websocket_refuses_a_bad_token(client):
    with client.websocket_connect("/api/ws") as line:
        line.send_json({"type": "auth", "token": "not-a-token"})
        with pytest.raises(Exception):  # noqa: B017  the server closes the line
            line.receive_json()


def test_any_member_changes_the_group_photo_but_not_the_building_chat(client, b):
    group = client.post(
        f"/api/buildings/{b['building']}/chat/groups",
        headers=b["georgi"],
        json={"name": "Съседи · Вход А", "memberIds": [b["petar_id"], b["elena_id"]]},
    ).json()
    png = base64.b64encode(b"\x89PNG fake picture").decode()
    upload = client.post(
        f"/api/buildings/{b['building']}/chat/attachments",
        headers=b["petar"],
        json={"filename": "вход.png", "contentType": "image/png", "data": png},
    ).json()
    url = f"/api/chat/conversations/{group['id']}/photo"
    changed = client.put(url, headers=b["petar"], json={"photoId": upload["id"]})
    assert changed.status_code == 200 and changed.json()["photoId"] == upload["id"]
    # Someone else's upload cannot be used.
    assert client.put(url, headers=b["georgi"], json={"photoId": upload["id"]}).status_code == 400
    assert client.put(url, headers=b["georgi"], json={"photoId": None}).json()["photoId"] is None
    assert client.put(url, headers=b["ivan"], json={"photoId": None}).status_code == 404
    building_chat = next(c for c in chats(client, b, "georgi").json() if c["kind"] == "BUILDING")
    put = client.put(f"/api/chat/conversations/{building_chat['id']}/photo", headers=b["georgi"], json={})
    assert put.status_code == 400


def test_a_day_has_a_cap_on_chat_files(client, b):
    """Files live in the database; one account must not be able to fill it."""
    png = base64.b64encode(b"\x89PNG fake picture").decode()

    def send():
        return client.post(
            f"/api/buildings/{b['building']}/chat/attachments",
            headers=b["georgi"],
            json={"filename": "x.png", "contentType": "image/png", "data": png},
        ).status_code

    assert [send() for _ in range(40)] == [201] * 40
    assert send() == 429


def test_only_the_author_deletes_a_message_and_everyone_sees_the_note(client, b):
    general = next(r["id"] for r in chats(client, b, "georgi").json() if r["kind"] == "BUILDING")
    mine = say(client, b, "georgi", general, "Грешно съобщение").json()
    # Nobody else deletes it: not a neighbour, not the manager (she hides instead), not an outsider.
    for who, status in (("petar", 403), ("maria", 403), ("ivan", 404)):
        assert client.delete(f"/api/chat/messages/{mine['id']}", headers=b[who]).status_code == status
    gone = client.delete(f"/api/chat/messages/{mine['id']}", headers=b["georgi"])
    assert gone.status_code == 200
    assert gone.json()["deleted"] and gone.json()["hidden"] and gone.json()["text"] == ""
    seen = client.get(f"/api/chat/conversations/{general}/messages", headers=b["petar"]).json()
    assert [(m["deleted"], m["text"]) for m in seen] == [(True, "")]
    assert client.get(f"/api/chat/conversations/{general}/search?q=Грешно", headers=b["petar"]).json() == []
    assert (
        next(r for r in chats(client, b, "petar").json() if r["id"] == general)["lastMessage"]["text"] == ""
    )
    # A second delete changes nothing; a message hidden by the management is not "deleted".
    assert client.delete(f"/api/chat/messages/{mine['id']}", headers=b["georgi"]).json()["deleted"]
    rude = say(client, b, "petar", general, "Груб коментар").json()
    hidden = client.post(f"/api/chat/messages/{rude['id']}/hide", headers=b["maria"]).json()
    assert hidden["hidden"] and not hidden["deleted"]
    assert client.delete(f"/api/chat/messages/{rude['id']}", headers=b["maria"]).status_code == 403
    assert client.delete(f"/api/chat/messages/{uuid.uuid4()}", headers=b["georgi"]).status_code == 404


def test_deleting_works_in_direct_chats_and_takes_the_file_away(client, b):
    png = base64.b64encode(b"\x89PNG fake picture").decode()
    upload = client.post(
        f"/api/buildings/{b['building']}/chat/attachments",
        headers=b["georgi"],
        json={"filename": "грешка.png", "contentType": "image/png", "data": png},
    ).json()
    sent = client.post(
        f"/api/buildings/{b['building']}/chat/direct/{b['petar_id']}/messages",
        headers=b["georgi"],
        json={"clientId": str(uuid.uuid4()), "attachmentId": upload["id"]},
    ).json()
    cid, message = sent["conversationId"], sent["message"]
    assert client.get(f"/api/chat/attachments/{upload['id']}", headers=b["petar"]).status_code == 200
    # Петър is in the chat but it is not his message; the manager is not in this chat at all.
    assert client.delete(f"/api/chat/messages/{message['id']}", headers=b["petar"]).status_code == 403
    assert client.delete(f"/api/chat/messages/{message['id']}", headers=b["maria"]).status_code == 404
    assert (
        client.delete(f"/api/chat/messages/{message['id']}", headers=b["georgi"]).json()["attachment"] is None
    )
    assert client.get(f"/api/chat/attachments/{upload['id']}", headers=b["petar"]).status_code == 404
    assert client.get(f"/api/chat/conversations/{cid}/attachments", headers=b["petar"]).json() == []
    seen = client.get(f"/api/chat/conversations/{cid}/messages", headers=b["petar"]).json()
    assert [(m["deleted"], m["attachment"]) for m in seen] == [(True, None)]


def test_only_the_author_edits_and_everyone_sees_it_was_edited(client, b):
    general = next(r["id"] for r in chats(client, b, "georgi").json() if r["kind"] == "BUILDING")
    mine = say(client, b, "georgi", general, "Събранието е в четвъртък").json()
    assert not mine["edited"]
    for who, status in (("petar", 403), ("maria", 403), ("ivan", 404)):
        assert (
            client.patch(
                f"/api/chat/messages/{mine['id']}", headers=b[who], json={"text": "Чуждо"}
            ).status_code
            == status
        )
    assert (
        client.patch(
            f"/api/chat/messages/{mine['id']}", headers=b["georgi"], json={"text": "   "}
        ).status_code
        == 400
    )
    edited = client.patch(
        f"/api/chat/messages/{mine['id']}", headers=b["georgi"], json={"text": "Събранието е в петък"}
    ).json()
    assert edited["edited"] and edited["text"] == "Събранието е в петък"
    seen = client.get(f"/api/chat/conversations/{general}/messages", headers=b["petar"]).json()
    assert [(m["text"], m["edited"]) for m in seen] == [("Събранието е в петък", True)]
    # A deleted message cannot be brought back by editing it.
    client.delete(f"/api/chat/messages/{mine['id']}", headers=b["georgi"])
    assert (
        client.patch(
            f"/api/chat/messages/{mine['id']}", headers=b["georgi"], json={"text": "Пак"}
        ).status_code
        == 409
    )


def test_an_answer_quotes_a_message_of_the_same_conversation(client, b):
    general = next(r["id"] for r in chats(client, b, "georgi").json() if r["kind"] == "BUILDING")
    question = say(client, b, "maria", general, "Кой ще дойде в петък?").json()
    body = {"clientId": str(uuid.uuid4()), "text": "Аз", "replyToId": question["id"]}
    answer = client.post(f"/api/chat/conversations/{general}/messages", headers=b["georgi"], json=body).json()
    assert answer["replyTo"]["id"] == question["id"]
    assert (
        answer["replyTo"]["senderName"] == "Мария Иванова"
        and answer["replyTo"]["text"] == "Кой ще дойде в петък?"
    )
    # Not a message of another conversation.
    direct = first_direct(client, b, "georgi", "petar").json()["conversationId"]
    elsewhere = {"clientId": str(uuid.uuid4()), "text": "Аз", "replyToId": question["id"]}
    assert (
        client.post(
            f"/api/chat/conversations/{direct}/messages", headers=b["georgi"], json=elsewhere
        ).status_code
        == 400
    )
    # The quoted message is deleted: the quote says so, without its text.
    client.delete(f"/api/chat/messages/{question['id']}", headers=b["maria"])
    seen = client.get(f"/api/chat/conversations/{general}/messages", headers=b["petar"]).json()
    quote = next(m for m in seen if m["id"] == answer["id"])["replyTo"]
    assert quote["hidden"] and quote["text"] == ""


def test_only_the_management_pins_in_the_building_chat(client, b):
    general = next(r["id"] for r in chats(client, b, "georgi").json() if r["kind"] == "BUILDING")
    note = say(client, b, "georgi", general, "Асансьорът е поправен").json()
    pin = f"/api/chat/conversations/{general}/pin"
    assert not client.get(f"/api/chat/conversations/{general}", headers=b["georgi"]).json()["canPin"]
    assert client.put(pin, headers=b["georgi"], json={"messageId": note["id"]}).status_code == 403
    assert client.put(pin, headers=b["ivan"], json={"messageId": note["id"]}).status_code == 404
    detail = client.put(pin, headers=b["maria"], json={"messageId": note["id"]}).json()
    assert detail["canPin"] and detail["pinnedMessage"]["id"] == note["id"]
    seen = client.get(f"/api/chat/conversations/{general}", headers=b["petar"]).json()
    assert seen["pinnedMessage"]["text"] == "Асансьорът е поправен"
    assert client.put(pin, headers=b["georgi"], json={"messageId": None}).status_code == 403
    # Deleting the pinned message takes it down.
    client.delete(f"/api/chat/messages/{note['id']}", headers=b["georgi"])
    assert (
        client.get(f"/api/chat/conversations/{general}", headers=b["petar"]).json()["pinnedMessage"] is None
    )
    assert client.put(pin, headers=b["maria"], json={"messageId": note["id"]}).status_code == 400


def test_any_member_pins_in_a_group_or_a_direct_chat(client, b):
    direct = first_direct(client, b, "georgi", "petar", "Ключът е при мен").json()
    cid, message = direct["conversationId"], direct["message"]
    pin = f"/api/chat/conversations/{cid}/pin"
    assert client.get(f"/api/chat/conversations/{cid}", headers=b["petar"]).json()["canPin"]
    assert (
        client.put(pin, headers=b["petar"], json={"messageId": message["id"]}).json()["pinnedMessage"]["id"]
        == (message["id"])
    )
    assert client.put(pin, headers=b["georgi"], json={"messageId": None}).json()["pinnedMessage"] is None
    assert client.put(pin, headers=b["elena"], json={"messageId": message["id"]}).status_code == 404
    other = say(
        client,
        b,
        "maria",
        next(r["id"] for r in chats(client, b, "maria").json() if r["kind"] == "BUILDING"),
        "Друг чат",
    ).json()
    assert client.put(pin, headers=b["georgi"], json={"messageId": other["id"]}).status_code == 400
