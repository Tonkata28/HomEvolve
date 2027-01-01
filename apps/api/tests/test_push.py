"""Push notifications (NOT03): devices, the account's push settings, and what goes out."""

import pytest

from app.push import sender, texts
from tests.test_notifications import b  # noqa: F401  (the building with Мария, Георги, Елена, ...)

CHROME = "https://fcm.googleapis.com/fcm/send/abc123-device"
KEYS = {"p256dh": "BPublicKeyOfTheBrowser", "auth": "secretAuth"}


def poll(client, b):  # noqa: F811
    body = {"question": "Да боядисаме ли входа?", "options": ["Да", "Не"], "days": 7, "condominiumId": b["a"]}
    response = client.post(f"/api/buildings/{b['building']}/polls", headers=b["maria"], json=body)
    assert response.status_code == 201, response.text


def subscribe(client, b, who, address=CHROME, platform="web"):  # noqa: F811
    body = {"platform": platform, "address": address, "keys": KEYS if platform == "web" else None}
    response = client.post("/api/push/subscriptions", headers=b[who], json=body)
    assert response.status_code == 204, response.text


def test_all_kinds_are_on_until_switched_off(client, b):  # noqa: F811
    prefs = client.get("/api/push/preferences", headers=b["georgi"]).json()
    assert prefs == {
        "chat": True,
        "polls": True,
        "meetings": True,
        "issues": True,
        "finance": True,
        "announcements": True,
        "requests": True,
        "buildings": True,
        "email": True,
    }
    prefs["polls"] = False
    assert client.put("/api/push/preferences", headers=b["georgi"], json=prefs).status_code == 200
    assert client.get("/api/push/preferences", headers=b["georgi"]).json()["polls"] is False
    bad = client.put("/api/push/preferences", headers=b["georgi"], json={"polls": "no"})
    assert bad.status_code == 400


def test_a_new_notification_goes_to_every_device_of_the_person(client, b):  # noqa: F811
    subscribe(client, b, "georgi")
    subscribe(client, b, "georgi", address="android-registration-token-1", platform="android")
    poll(client, b)

    sent = sender.outbox
    assert {p.platform for p in sent} == {"web", "android"}
    [message] = {p.payload["id"]: p.payload for p in sent}.values()
    assert message["title"] == "Нова анкета: Да боядисаме ли входа?"
    assert message["body"].startswith("Краен срок: ") and message["body"].endswith(" · Известия")
    assert message["url"] == f"/buildings/{b['building']}/community?tab=polls"
    # The same id as in the bell, so opening the message marks the right row read.
    [item] = client.get("/api/notifications", headers=b["georgi"]).json()["items"]
    assert item["id"] == message["id"]


def test_a_kind_switched_off_for_push_stays_in_the_bell_only(client, b):  # noqa: F811
    subscribe(client, b, "georgi")
    prefs = client.get("/api/push/preferences", headers=b["georgi"]).json() | {"polls": False}
    client.put("/api/push/preferences", headers=b["georgi"], json=prefs)
    poll(client, b)
    assert sender.outbox == []
    assert len(client.get("/api/notifications", headers=b["georgi"]).json()["items"]) == 1


def test_no_push_when_the_bell_gets_nothing(client, b):  # noqa: F811
    subscribe(client, b, "maria")  # the author of the poll gets no notification
    poll(client, b)
    assert [p for p in sender.outbox if p.address == CHROME] == []


def test_a_device_follows_the_account_that_signed_in_last_and_leaves_on_sign_out(client, b):  # noqa: F811
    subscribe(client, b, "georgi")
    subscribe(client, b, "elena")  # the same browser, now Елена's
    poll(client, b)
    assert {p.user_id for p in sender.outbox} == {sender.outbox[0].user_id}
    [notification] = client.get("/api/notifications", headers=b["elena"]).json()["items"]
    assert sender.outbox[0].payload["id"] == notification["id"]

    # Георги cannot remove Елена's device; Елена can.
    client.post("/api/push/subscriptions/remove", headers=b["georgi"], json={"address": CHROME})
    sender.outbox.clear()
    poll(client, b)
    assert len(sender.outbox) == 1
    client.post("/api/push/subscriptions/remove", headers=b["elena"], json={"address": CHROME})
    sender.outbox.clear()
    poll(client, b)
    assert sender.outbox == []


@pytest.mark.parametrize(
    "address",
    [
        "http://fcm.googleapis.com/fcm/send/x",
        "https://localhost:3000/api/x",
        "https://evil.example/fcm.googleapis.com",
    ],
)
def test_only_the_browsers_push_services_are_accepted(client, b, address):  # noqa: F811
    body = {"platform": "web", "address": address, "keys": KEYS}
    assert client.post("/api/push/subscriptions", headers=b["georgi"], json=body).status_code == 400


def test_web_push_needs_the_browsers_keys(client, b):  # noqa: F811
    body = {"platform": "web", "address": CHROME}
    assert client.post("/api/push/subscriptions", headers=b["georgi"], json=body).status_code == 400


def test_config_says_what_is_set_up(client):
    assert set(client.get("/api/push/config").json()) == {"webPublicKey", "android"}


def test_texts_in_both_languages():
    params = {"amountCents": 123456, "number": 42, "receivedBy": "Мария", "receiptId": "r1"}
    title, body = texts.message("CASH_RECEIPT", params, "Сграда 1", "bg")
    assert (title, body) == (
        "Отчетено плащане в брой",
        "1234,56 € · разписка № 000042 · въведе Мария · Сграда 1",
    )
    title, body = texts.message("CASH_RECEIPT", params, "Building 1", "en")
    assert body == "1,234.56 € · receipt № 000042 · entered by Мария · Building 1"
    # Winter: Sofia is UTC+2.
    meeting = {"kind": "GENERAL", "startsAt": "2026-12-10T16:30:00", "place": "Входа"}
    assert texts.message("MEETING", meeting, "Б", "bg") == (
        "Покана за общо събрание",
        "10 декември, 18:30 · Входа · Б",
    )
    assert texts.target("CASH_RECEIPT", params, "b1") == "/buildings/b1/finance/cash/receipts/r1"


def test_web_transport_sends_payload_and_expiry(client, b, monkeypatch):  # noqa: F811
    import json

    from pydantic import SecretStr

    from app.config import get_settings

    calls = []
    monkeypatch.setattr(get_settings(), "vapid_public_key", "test-public")
    monkeypatch.setattr(get_settings(), "vapid_private_key", SecretStr("test-private"))
    monkeypatch.setattr("pywebpush.webpush", lambda **kwargs: calls.append(kwargs))
    monkeypatch.setattr(sender, "_send", sender._send_web)
    subscribe(client, b, "georgi")
    poll(client, b)
    assert len(calls) == 1
    sent = calls[0]
    assert sent["subscription_info"] == {"endpoint": CHROME, "keys": KEYS}
    assert sent["ttl"] == sender.TTL_SECONDS
    assert sent["timeout"] == sender.TIMEOUT_SECONDS
    message = json.loads(sent["data"])
    assert message["title"].startswith("Нова анкета:")
    assert message["url"].startswith("/buildings/")


@pytest.mark.parametrize("status", [404, 410])
def test_expired_web_subscription_is_removed(client, b, db, monkeypatch, status):  # noqa: F811
    import requests
    from pywebpush import WebPushException
    from sqlalchemy import select

    from app.push.models import PushSubscription

    subscribe(client, b, "georgi")

    def gone(**kwargs):
        response = requests.Response()
        response.status_code = status
        raise WebPushException("Subscription gone", response=response)

    monkeypatch.setattr(sender, "web_public_key", lambda: "test-public")
    monkeypatch.setattr("pywebpush.webpush", gone)
    monkeypatch.setattr(sender, "_send", sender._send_web)
    poll(client, b)
    assert db.scalar(select(PushSubscription).where(PushSubscription.address == CHROME)) is None


def test_temporary_push_error_keeps_subscription_and_notification(client, b, db, monkeypatch):  # noqa: F811
    import requests
    from pywebpush import WebPushException
    from sqlalchemy import select

    from app.push.models import PushSubscription

    subscribe(client, b, "georgi")

    def unavailable(**kwargs):
        response = requests.Response()
        response.status_code = 503
        raise WebPushException("Temporary failure", response=response)

    monkeypatch.setattr(sender, "web_public_key", lambda: "test-public")
    monkeypatch.setattr("pywebpush.webpush", unavailable)
    monkeypatch.setattr(sender, "_send", sender._send_web)
    poll(client, b)
    assert db.scalar(select(PushSubscription).where(PushSubscription.address == CHROME)) is not None
    assert len(client.get("/api/notifications", headers=b["georgi"]).json()["items"]) == 1


def test_fee_period_and_english_meeting_wording():
    fee = {"unitId": "u", "amountCents": 4550, "period": "2026-12-01"}
    assert texts.message("FEE_CHARGED", fee, "Липите", "bg")[1] == "45,50 € · декември 2026 · Липите"
    assert texts.message("FEE_CHARGED", fee, "Lipite", "en")[1] == "45.50 € · December 2026 · Lipite"
    meeting = {"kind": "EXTRAORDINARY", "startsAt": "2026-12-10T16:30:00", "place": "Входа"}
    assert texts.message("MEETING", meeting, "", "en")[0] == "Invitation to an extraordinary general meeting"
    meeting["kind"] = "GENERAL"
    assert texts.message("MEETING", meeting, "", "en")[0] == "Invitation to a general meeting"
    assert texts.message("MEETING", meeting, "", "bg")[0] == "Покана за общо събрание"
