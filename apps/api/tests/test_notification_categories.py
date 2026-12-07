"""Every advertised category respects its push switch and targets a useful destination."""

import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.auth.models import User
from app.community.models import Poll
from app.db import utcnow
from app.notifications import service
from app.notifications.models import Notification
from app.notifications.reminders import poll_deadlines
from app.push import sender, texts
from tests.test_notifications import b  # noqa: F401
from tests.test_push import poll, subscribe

PARAMS = {
    "author": "Мария",
    "text": "Проверка",
    "title": "Лампа",
    "question": "Да ремонтираме ли?",
    "conversationId": "chat-1",
    "messageId": "message-1",
    "pollId": "poll-1",
    "issueId": "issue-1",
    "startsAt": "2026-12-10T16:30:00",
    "closesAt": "2026-12-12T12:00:00",
    "kind": "GENERAL",
    "place": "Входа",
    "amountCents": 500,
    "period": "2026-12-01",
    "unitId": "unit-1",
    "unitLabel": "Ап. 2",
    "dueCents": 500,
    "managerName": "Мария",
    "due": "2026-12-20",
    "approved": True,
    "unit": "2",
    "entrance": "А",
    "name": "Тест",
    "role": "OWNER",
    "number": 1,
    "receiptId": "receipt-1",
    "receivedBy": "Мария",
    "buildingName": "Тестова",
    "by": "Мария",
    "byId": "user-1",
    "note": "Подменена",
    "reason": "Грешка",
    "meetingId": "meeting-1",
    "online": True,
    "expenseId": "expense-1",
    "supplier": "ЕВН",
    "needsCheck": False,
    "checkId": "check-1",
    "result": "OK",
    "differenceCents": 0,
    "starts": "2026-12-01",
    "itemId": "item-1",
    "category": "CONTRACT",
    "topicId": "topic-1",
    "company": "Ремонт ООД",
}


@pytest.mark.parametrize("kind", list(service.Kind))
def test_every_kind_obeys_its_push_category(client, b, db, kind):  # noqa: F811
    subscribe(client, b, "georgi")
    user = db.scalar(select(User).where(User.email == "georgi.not@example.com"))
    building_id = uuid.UUID(b["building"])
    service.notify(db, {user.id}, building_id, kind, PARAMS)
    db.commit()
    assert len(sender.outbox) == 1
    message = sender.outbox[0].payload
    assert message["title"] != "Ново известие"
    assert message["url"] == texts.target(kind, PARAMS, b["building"])
    prefs = client.get("/api/push/preferences", headers=b["georgi"]).json()
    category = sender.CATEGORY[kind.value]
    prefs[category] = False
    assert client.put("/api/push/preferences", headers=b["georgi"], json=prefs).status_code == 200
    sender.outbox.clear()
    service.notify(db, {user.id}, building_id, kind, PARAMS)
    db.commit()
    assert sender.outbox == []
    notices = client.get("/api/notifications", headers=b["georgi"]).json()["items"]
    assert len(notices) == 2  # push off does not hide the bell


@pytest.mark.parametrize("kind", list(service.Kind))
def test_per_building_switches_and_important_exceptions(client, b, db, kind):  # noqa: F811
    user = db.scalar(select(User).where(User.email == "georgi.not@example.com"))
    settings = {
        "chat": False,
        "polls": False,
        "meetings": False,
        "issues": False,
        "finance": False,
        "important": True,
        "muteChat": False,
    }
    response = client.put(f"/api/profile/notifications/{b['building']}", headers=b["georgi"], json=settings)
    assert response.status_code == 200
    service.notify(db, {user.id}, uuid.UUID(b["building"]), kind, PARAMS)
    db.commit()
    notices = client.get("/api/notifications", headers=b["georgi"]).json()["items"]
    assert len(notices) == (1 if service.SETTING[kind] is None else 0)


def test_new_report_notifies_only_the_correct_entrances_manager(client, b):  # noqa: F811
    subscribe(client, b, "maria")
    subscribe(client, b, "ivan", address="https://fcm.googleapis.com/fcm/send/other-entrance")
    issue = client.post(
        f"/api/buildings/{b['building']}/issues",
        headers=b["georgi"],
        json={
            "title": "Счупена лампа",
            "description": "На втория етаж",
            "entrance": "А",
            "floor": 2,
        },
    )
    assert issue.status_code == 201
    [push] = sender.outbox
    assert push.payload["title"] == "Нов сигнал: Счупена лампа"
    assert len(client.get("/api/notifications", headers=b["maria"]).json()["items"]) == 1
    assert client.get("/api/notifications", headers=b["ivan"]).json()["items"] == []


def test_poll_deadline_reminder_is_once_and_ignores_closed_and_future_polls(client, b, db):  # noqa: F811
    subscribe(client, b, "georgi")
    poll(client, b)
    sender.outbox.clear()
    item = db.scalar(select(Poll))
    now = utcnow()
    item.created_at = now - timedelta(days=2)
    item.closes_at = now + timedelta(hours=12)
    db.commit()
    poll_deadlines(db, now)
    poll_deadlines(db, now + timedelta(minutes=1))
    assert len(sender.outbox) == 1
    assert sender.outbox[0].payload["title"].startswith("Анкетата приключва скоро:")
    reminders = list(db.scalars(select(Notification).where(Notification.kind == "POLL_DEADLINE")))
    assert len({n.user_id for n in reminders}) == len(reminders)


@pytest.mark.parametrize("state", ["expired", "closed", "far", "new"])
def test_no_poll_reminder_outside_its_delivery_window(client, b, db, state):  # noqa: F811
    subscribe(client, b, "georgi")
    poll(client, b)
    sender.outbox.clear()
    item = db.scalar(select(Poll))
    now = utcnow()
    item.created_at = now - timedelta(days=2)
    item.closes_at = now + timedelta(hours=12)
    if state == "expired":
        item.closes_at = now - timedelta(minutes=1)
    elif state == "closed":
        item.closed_at = now - timedelta(minutes=1)
    elif state == "far":
        item.closes_at = now + timedelta(days=3)
    else:
        item.created_at = now
    db.commit()
    poll_deadlines(db, now)
    assert sender.outbox == []
