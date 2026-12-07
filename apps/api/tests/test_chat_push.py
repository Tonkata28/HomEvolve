"""Chat messages create notifications after commit, honoring audience and mute settings."""

import uuid

from app.push import sender, texts
from tests.test_chat import b, chats, first_direct, say  # noqa: F401
from tests.test_push import subscribe


def bell(client, b, who):  # noqa: F811
    return client.get("/api/notifications", headers=b[who]).json()["items"]


def preferences(client, b, **changes):  # noqa: F811
    path = f"/api/profile/notifications/{b['building']}"
    prefs = client.get(path, headers=b["georgi"]).json() | changes
    assert client.put(path, headers=b["georgi"], json=prefs).status_code == 200


def test_first_direct_message_notifies_only_its_recipient(client, b):  # noqa: F811
    subscribe(client, b, "georgi")
    subscribe(client, b, "maria", address="https://fcm.googleapis.com/fcm/send/author")
    response = first_direct(client, b, "maria", "georgi", "Тестово лично съобщение")
    assert response.status_code == 201
    [notice] = bell(client, b, "georgi")
    assert notice["kind"] == "CHAT_MESSAGE"
    assert notice["params"]["messageId"] == response.json()["message"]["id"]
    assert bell(client, b, "maria") == bell(client, b, "elena") == bell(client, b, "ivan") == []
    [push] = sender.outbox
    assert push.payload["title"] == "Ново съобщение от Мария Иванова"
    assert "Тестово лично съобщение" in push.payload["body"]
    assert push.payload["url"] == f"/buildings/{b['building']}/chat/{response.json()['conversationId']}"


def test_retry_of_same_message_never_duplicates_push(client, b):  # noqa: F811
    subscribe(client, b, "georgi")
    body = {"clientId": str(uuid.uuid4()), "text": "Едно съобщение"}
    path = f"/api/buildings/{b['building']}/chat/direct/{b['georgi_id']}/messages"
    for _ in range(2):
        assert client.post(path, headers=b["maria"], json=body).status_code == 201
    assert len(bell(client, b, "georgi")) == len(sender.outbox) == 1


def test_muted_direct_conversation_stays_quiet(client, b):  # noqa: F811
    conversation = first_direct(client, b, "maria", "georgi").json()["conversationId"]
    subscribe(client, b, "georgi")
    path = f"/api/chat/conversations/{conversation}/state"
    assert client.patch(path, headers=b["georgi"], json={"mute": "forever"}).status_code == 200
    before = len(bell(client, b, "georgi"))
    assert say(client, b, "maria", conversation, "Заглушено").status_code == 201
    assert len(bell(client, b, "georgi")) == before
    assert sender.outbox == []


def test_account_push_switch_does_not_remove_in_app_chat_notification(client, b):  # noqa: F811
    subscribe(client, b, "georgi")
    prefs = client.get("/api/push/preferences", headers=b["georgi"]).json() | {"chat": False}
    assert client.put("/api/push/preferences", headers=b["georgi"], json=prefs).status_code == 200
    assert first_direct(client, b, "maria", "georgi").status_code == 201
    assert len(bell(client, b, "georgi")) == 1
    assert sender.outbox == []


def test_building_chat_setting_off_prevents_chat_notifications(client, b):  # noqa: F811
    preferences(client, b, chat=False)
    subscribe(client, b, "georgi")
    assert first_direct(client, b, "maria", "georgi").status_code == 201
    assert bell(client, b, "georgi") == []
    assert sender.outbox == []


def test_muting_building_chat_does_not_mute_personal_messages(client, b):  # noqa: F811
    preferences(client, b, muteChat=True)
    subscribe(client, b, "georgi")
    general = chats(client, b, "maria").json()[0]["id"]
    assert say(client, b, "maria", general, "Общ чат").status_code == 201
    assert bell(client, b, "georgi") == []
    assert first_direct(client, b, "maria", "georgi", "Личен чат").status_code == 201
    assert len(sender.outbox) == 1


def test_group_only_notifies_its_current_members(client, b):  # noqa: F811
    group = client.post(
        f"/api/buildings/{b['building']}/chat/groups",
        headers=b["maria"],
        json={
            "name": "Тестова група",
            "memberIds": [b["georgi_id"], b["petar_id"]],
        },
    )
    assert group.status_code == 201
    group_id = group.json()["id"]
    assert client.post(f"/api/chat/conversations/{group_id}/leave", headers=b["petar"]).status_code == 204
    assert say(client, b, "maria", group_id, "Само за останалите участници").status_code == 201
    kinds = sorted(n["kind"] for n in bell(client, b, "georgi"))
    assert kinds == ["CHAT_GROUP_ADDED", "CHAT_MESSAGE"]
    assert [n["kind"] for n in bell(client, b, "petar")] == ["CHAT_GROUP_ADDED"]
    assert bell(client, b, "elena") == []
    assert bell(client, b, "maria") == []  # the author is not told about her own group


def test_chat_texts_and_destination_in_english():
    params = {"author": "Maria", "conversationId": "conversation-1", "text": "Hello"}
    assert texts.message("CHAT_MESSAGE", params, "Building", "en") == (
        "New message from Maria",
        "Hello · Building",
    )
    assert texts.target("CHAT_MESSAGE", params, "b1") == "/buildings/b1/chat/conversation-1"
    assert (
        texts.message("CHAT_MESSAGE", params | {"text": ""}, "Building", "en")[1] == "Attachment · Building"
    )


def test_reading_the_chat_reads_its_notifications_but_not_others(client, b):  # noqa: F811
    conversation = first_direct(client, b, "maria", "georgi", "Първо").json()["conversationId"]
    assert say(client, b, "maria", conversation, "Второ").status_code == 201
    condominium = str(b["condo"].id)
    body = {"question": "Да боядисаме ли?", "options": ["Да", "Не"], "days": 7, "condominiumId": condominium}
    poll = client.post(f"/api/buildings/{b['building']}/polls", headers=b["maria"], json=body)
    assert poll.status_code == 201, poll.text
    before = client.get("/api/notifications", headers=b["georgi"]).json()
    assert before["unread"] == 3, [n["kind"] for n in before["items"]]

    path = f"/api/chat/conversations/{conversation}/read"
    assert client.post(path, headers=b["georgi"]).status_code == 204
    data = client.get("/api/notifications", headers=b["georgi"]).json()
    assert data["unread"] == 1
    assert [n["kind"] for n in data["items"] if not n["read"]] == ["POLL"]


def test_a_deleted_message_leaves_the_bell_and_an_edited_one_shows_its_new_text(client, b):  # noqa: F811
    sent = first_direct(client, b, "maria", "georgi", "Грешен текст").json()
    message_id = sent["message"]["id"]
    path = f"/api/chat/messages/{message_id}"
    edited = client.patch(path, headers=b["maria"], json={"text": "Верен текст"})
    assert edited.status_code == 200, edited.text
    [notice] = bell(client, b, "georgi")
    assert notice["params"]["text"] == "Верен текст"

    assert client.delete(f"/api/chat/messages/{message_id}", headers=b["maria"]).status_code == 200
    assert bell(client, b, "georgi") == []


def test_a_message_hidden_by_the_management_leaves_the_bell(client, b):  # noqa: F811
    general = chats(client, b, "georgi").json()[0]["id"]
    rude = say(client, b, "georgi", general, "Грубо съобщение").json()
    assert any(n["params"].get("messageId") == rude["id"] for n in bell(client, b, "elena"))
    assert client.post(f"/api/chat/messages/{rude['id']}/hide", headers=b["maria"]).status_code == 200
    assert not any(n["params"].get("messageId") == rude["id"] for n in bell(client, b, "elena"))
