"""Tagging neighbours with @ and reacting to messages in the chat."""

import asyncio
import json
import uuid

from app.chat import router as chat_router
from app.push import sender
from tests.test_chat import b, chats, first_direct, say  # noqa: F401
from tests.test_push import subscribe


def bell(client, b, who):  # noqa: F811
    return client.get("/api/notifications", headers=b[who]).json()["items"]


def general(client, b, who="maria"):  # noqa: F811
    return next(r["id"] for r in chats(client, b, who).json() if r["kind"] == "BUILDING")


def messages(client, b, who, conversation_id):  # noqa: F811
    return client.get(f"/api/chat/conversations/{conversation_id}/messages", headers=b[who]).json()


def react(client, b, who, message_id, emoji):  # noqa: F811
    return client.put(f"/api/chat/messages/{message_id}/reaction", headers=b[who], json={"emoji": emoji})


def test_a_tag_is_found_by_the_full_name_of_a_member(client, b):  # noqa: F811
    chat = general(client, b)
    sent = say(client, b, "maria", chat, "@георги петров, ела довечера. И @Петър Николов!").json()
    assert sorted(m["name"] for m in sent["mentions"]) == ["Георги Петров", "Петър Николов"]
    assert not sent["mentionsMe"]
    seen = next(m for m in messages(client, b, "georgi", chat) if m["id"] == sent["id"])
    assert seen["mentionsMe"]
    # Not a longer word, not an e-mail address, not someone outside the building, not oneself.
    for text in ("@Георги Петровски", "georgi@Георги Петров", "@Иван Външен", "@Мария Иванова"):
        assert say(client, b, "maria", chat, text).json()["mentions"] == [], text


def test_nobody_is_tagged_in_a_direct_chat_or_outside_a_group(client, b):  # noqa: F811
    direct = first_direct(client, b, "maria", "georgi", "@Георги Петров здравей").json()
    assert direct["message"]["mentions"] == []
    group = client.post(
        f"/api/buildings/{b['building']}/chat/groups",
        headers=b["maria"],
        json={"name": "Двор", "memberIds": [b["georgi_id"], b["petar_id"]]},
    ).json()
    sent = say(client, b, "maria", group["id"], "@Петър Николов и @Елена Стоянова").json()
    assert [m["name"] for m in sent["mentions"]] == ["Петър Николов"]


def test_a_tag_notifies_even_in_a_muted_chat(client, b):  # noqa: F811
    chat = general(client, b)
    path = f"/api/profile/notifications/{b['building']}"
    prefs = client.get(path, headers=b["georgi"]).json() | {"muteChat": True}
    assert client.put(path, headers=b["georgi"], json=prefs).status_code == 200
    subscribe(client, b, "georgi")
    assert say(client, b, "maria", chat, "Без таг").status_code == 201
    assert bell(client, b, "georgi") == []
    sent = say(client, b, "maria", chat, "@Георги Петров виж това").json()
    [notice] = bell(client, b, "georgi")
    assert notice["kind"] == "CHAT_MENTION" and notice["params"]["messageId"] == sent["id"]
    [push] = sender.outbox
    assert push.payload["title"] == "Мария Иванова те спомена"
    assert push.payload["url"] == f"/buildings/{b['building']}/chat/{chat}"
    # The others get the ordinary message; the tagged one only „спомена те“.
    assert [n["kind"] for n in bell(client, b, "petar")] == ["CHAT_MESSAGE", "CHAT_MESSAGE"]
    # Reading the chat reads the notice too; deleting the message takes it away.
    assert client.post(f"/api/chat/conversations/{chat}/read", headers=b["georgi"]).status_code == 204
    assert bell(client, b, "georgi")[0]["read"]
    client.delete(f"/api/chat/messages/{sent['id']}", headers=b["maria"])
    assert bell(client, b, "georgi") == []


def test_the_chat_switch_off_also_silences_tags(client, b):  # noqa: F811
    path = f"/api/profile/notifications/{b['building']}"
    prefs = client.get(path, headers=b["georgi"]).json() | {"chat": False}
    assert client.put(path, headers=b["georgi"], json=prefs).status_code == 200
    assert say(client, b, "maria", general(client, b), "@Георги Петров").status_code == 201
    assert bell(client, b, "georgi") == []


def test_editing_in_a_tag_tells_only_the_newly_tagged(client, b):  # noqa: F811
    chat = general(client, b)
    sent = say(client, b, "maria", chat, "@Георги Петров здравей").json()
    edit = client.patch(
        f"/api/chat/messages/{sent['id']}",
        headers=b["maria"],
        json={"text": "@Георги Петров и @Елена Стоянова, здравейте"},
    ).json()
    assert sorted(m["name"] for m in edit["mentions"]) == ["Георги Петров", "Елена Стоянова"]
    assert [n["kind"] for n in bell(client, b, "georgi")] == ["CHAT_MENTION"]
    elena = bell(client, b, "elena")
    assert sorted(n["kind"] for n in elena) == ["CHAT_MENTION", "CHAT_MESSAGE"]
    assert all(n["params"]["text"].startswith("@Георги Петров и @Елена") for n in elena)


def test_one_reaction_per_person_that_can_be_changed_and_taken_back(client, b):  # noqa: F811
    chat = general(client, b)
    note = say(client, b, "maria", chat, "Утре спира водата").json()
    assert note["reactions"] == []
    assert react(client, b, "georgi", note["id"], "👍").status_code == 200
    out = react(client, b, "petar", note["id"], "👍").json()
    assert out["reactions"] == [
        {"emoji": "👍", "count": 2, "mine": True, "names": ["Георги Петров", "Петър Николов"]}
    ]
    out = react(client, b, "georgi", note["id"], "😢").json()
    assert [(r["emoji"], r["count"], r["mine"]) for r in out["reactions"]] == [
        ("👍", 1, False),
        ("😢", 1, True),
    ]
    out = react(client, b, "georgi", note["id"], None).json()
    assert [(r["emoji"], r["count"]) for r in out["reactions"]] == [("👍", 1)]
    seen = next(m for m in messages(client, b, "maria", chat) if m["id"] == note["id"])
    assert seen["reactions"][0]["names"] == ["Петър Николов"]
    # Only the short list; nobody outside the chat; nothing on a deleted message.
    assert react(client, b, "georgi", note["id"], "🦄").status_code == 400
    assert react(client, b, "ivan", note["id"], "👍").status_code == 404
    client.delete(f"/api/chat/messages/{note['id']}", headers=b["maria"])
    assert react(client, b, "georgi", note["id"], "👍").status_code == 409
    gone = next(m for m in messages(client, b, "petar", chat) if m["id"] == note["id"])
    assert gone["reactions"] == []


def test_no_reactions_in_a_blocked_direct_chat(client, b):  # noqa: F811
    direct = first_direct(client, b, "maria", "georgi", "Здравей").json()
    message_id = direct["message"]["id"]
    assert react(client, b, "georgi", message_id, "❤️").status_code == 200
    assert client.put(f"/api/chat/blocks/{b['maria_id']}", headers=b["georgi"]).status_code == 204
    assert react(client, b, "maria", message_id, "👍").status_code == 403
    assert react(client, b, "elena", message_id, "👍").status_code == 404


def test_a_reaction_nudges_the_open_chats(client, b):  # noqa: F811
    chat = general(client, b)
    note = say(client, b, "maria", chat, "Здравейте").json()
    token = b["maria"]["Authorization"].removeprefix("Bearer ")
    with client.websocket_connect("/api/ws") as line:
        line.send_json({"type": "auth", "token": token})
        assert line.receive_json() == {"type": "ready"}
        assert react(client, b, "georgi", note["id"], "🙏").status_code == 200
        # Мария is the author: her bell is nudged too.
        events = [line.receive_json(), line.receive_json()]
        assert {"type": "chat", "buildingId": b["building"], "conversationId": chat} in events
    assert uuid.UUID(note["id"])


def test_the_author_hears_about_a_reaction_once(client, b):  # noqa: F811
    chat = general(client, b)
    note = say(client, b, "georgi", chat, "Утре почистване").json()
    subscribe(client, b, "georgi")
    assert react(client, b, "petar", note["id"], "👍").status_code == 200
    [notice] = [n for n in bell(client, b, "georgi") if n["kind"] == "CHAT_REACTION"]
    assert notice["params"]["emoji"] == "👍" and notice["params"]["author"] == "Петър Николов"
    [push] = sender.outbox
    assert push.payload["title"] == "Петър Николов реагира с 👍 на съобщението ти"
    # Another emoji changes the same notice, without a new push; taking it back removes it.
    react(client, b, "petar", note["id"], "❤️")
    [notice] = [n for n in bell(client, b, "georgi") if n["kind"] == "CHAT_REACTION"]
    assert notice["params"]["emoji"] == "❤️" and len(sender.outbox) == 1
    react(client, b, "petar", note["id"], None)
    assert [n for n in bell(client, b, "georgi") if n["kind"] == "CHAT_REACTION"] == []
    # Nothing for one's own message, nor for an author who muted the chat.
    react(client, b, "georgi", note["id"], "👍")
    path = f"/api/chat/conversations/{chat}/state"
    assert client.patch(path, headers=b["georgi"], json={"mute": "8h"}).status_code == 200
    react(client, b, "elena", note["id"], "😂")
    assert [n for n in bell(client, b, "georgi") if n["kind"] == "CHAT_REACTION"] == []


def test_only_the_management_tags_everyone(client, b):  # noqa: F811
    chat = general(client, b)
    by_neighbour = say(client, b, "georgi", chat, "@всички утре събрание").json()
    assert not by_neighbour["mentionsAll"]
    assert [n["kind"] for n in bell(client, b, "petar")] == ["CHAT_MESSAGE"]
    path = f"/api/profile/notifications/{b['building']}"
    prefs = client.get(path, headers=b["petar"]).json() | {"muteChat": True}
    assert client.put(path, headers=b["petar"], json=prefs).status_code == 200
    sent = say(client, b, "maria", chat, "@Всички, утре спира водата").json()
    assert sent["mentionsAll"] and not sent["mentionsMe"] and sent["mentions"] == []
    seen = next(m for m in messages(client, b, "petar", chat) if m["id"] == sent["id"])
    assert seen["mentionsMe"]
    for who in ("georgi", "petar", "elena"):
        assert bell(client, b, who)[0]["kind"] == "CHAT_MENTION", who
    assert bell(client, b, "ivan") == []
    # Not in a group, even from the management.
    group = client.post(
        f"/api/buildings/{b['building']}/chat/groups",
        headers=b["maria"],
        json={"name": "Двор", "memberIds": [b["georgi_id"], b["petar_id"]]},
    ).json()
    assert not say(client, b, "maria", group["id"], "@всички").json()["mentionsAll"]


def test_typing_reaches_the_others_in_the_conversation(client, b, monkeypatch):  # noqa: F811
    """Each WebSocket of the test client runs its own event loop, so the line itself is driven here."""
    chat = general(client, b)
    direct = first_direct(client, b, "maria", "georgi").json()["conversationId"]
    heard: list[tuple[set, dict]] = []
    monkeypatch.setattr(chat_router.hub, "publish", lambda people, event: heard.append((set(people), event)))

    async def say_typing(who, conversation_id, typing=None):
        typing = typing or chat_router._Typing(uuid.UUID(b[f"{who}_id"]))
        await typing.heard(json.dumps({"type": "typing", "conversationId": conversation_id}))
        return typing

    maria = asyncio.run(say_typing("maria", direct))
    [(people, event)] = heard
    assert people == {uuid.UUID(b["georgi_id"])}
    assert event == {
        "type": "typing",
        "conversationId": direct,
        "userId": b["maria_id"],
        "name": "Мария Иванова",
    }
    asyncio.run(say_typing("maria", direct, maria))  # again at once: not repeated
    assert len(heard) == 1
    asyncio.run(say_typing("maria", chat, maria))
    assert {b[f"{n}_id"] for n in ("georgi", "petar", "elena")} == {str(i) for i in heard[1][0]}
    # Someone outside the building, or outside the direct chat, or with a ping: nothing.
    asyncio.run(say_typing("ivan", chat))
    asyncio.run(say_typing("elena", direct))
    asyncio.run(chat_router._Typing(uuid.UUID(b["maria_id"])).heard("ping"))
    assert len(heard) == 2
    # A blocked direct chat: nothing either.
    assert client.put(f"/api/chat/blocks/{b['maria_id']}", headers=b["georgi"]).status_code == 204
    asyncio.run(say_typing("maria", direct))
    assert len(heard) == 2
