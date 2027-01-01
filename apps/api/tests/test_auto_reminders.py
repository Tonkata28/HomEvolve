"""Automatic reminders about unpaid fees, and important notifications by e-mail."""

from datetime import datetime, timedelta

from sqlalchemy import select

from app.auth.models import User
from app.db import local_today
from app.finance import reminders
from app.finance.models import Charge
from app.mail.service import mail_service
from app.notifications.models import Notification
from app.notifications.service import Kind, notify
from tests.test_finance import add_rule, building  # noqa: F401

# 12:00 in Sofia (UTC+2 in winter, UTC+3 in summer: either way inside the daytime window).
NOON = datetime.combine(local_today(), datetime.min.time()) + timedelta(hours=10)
NIGHT = datetime.combine(local_today(), datetime.min.time()) + timedelta(hours=1)


def late(db, days):
    for charge in db.scalars(select(Charge)):
        charge.due_date = local_today() - timedelta(days=days)
    db.commit()


def reminders_of(db, email):
    user = db.scalar(select(User).where(User.email == email))
    return list(
        db.scalars(
            select(Notification).where(
                Notification.user_id == user.id, Notification.kind == Kind.FEE_REMINDER.value
            )
        )
    )


def test_reminds_a_late_unit_by_bell_and_email_then_waits(client, db, building):  # noqa: F811
    add_rule(client, building)
    late(db, 6)
    mail_service.outbox.clear()

    assert (
        reminders.automatic(db, NOON) == 2
    )  # every apartment owes; Георги (ап. 2) and Елена (ап. 3) have accounts
    [notice] = reminders_of(db, "georgi.fin@example.com")
    assert notice.params["automatic"] is True and notice.params["dueCents"] == 500
    assert "managerName" not in notice.params
    mails = [m for m in mail_service.outbox if m.to == "georgi.fin@example.com"]
    assert len(mails) == 1
    assert "Напомняне за неплатени такси" in mails[0].subject
    assert "автоматично напомняне" in mails[0].text
    assert f"/buildings/{building['building_id']}/finance" in mails[0].text

    # The next run, and the next days, stay quiet until the interval has passed.
    assert reminders.automatic(db, NOON) == 0
    for notice in db.scalars(select(Notification).where(Notification.kind == Kind.FEE_REMINDER.value)):
        notice.created_at = NOON - timedelta(days=7, minutes=1)  # a week before the run, at any hour
    db.commit()
    assert reminders.automatic(db, NOON) == 2
    assert len(reminders_of(db, "georgi.fin@example.com")) == 2


def test_waits_for_the_days_after_the_due_date_and_for_daytime(client, db, building):  # noqa: F811
    add_rule(client, building)
    late(db, 4)
    assert reminders.automatic(db, NOON) == 0
    late(db, 5)
    assert reminders.automatic(db, NIGHT) == 0
    assert reminders.automatic(db, NOON) == 2


def test_a_reminder_by_hand_counts_and_paid_units_are_left_alone(client, db, building):  # noqa: F811
    add_rule(client, building)
    late(db, 10)
    remind = client.post(f"/api/units/{building['unit']}/remind", headers=building["manager"])
    assert remind.status_code == 200
    # Ап. 2 was reminded by hand just now; only Елена's ап. 3 gets the automatic one.
    assert reminders.automatic(db, NOON) == 1
    assert len(reminders_of(db, "georgi.fin@example.com")) == 1


def test_only_important_kinds_are_emailed_and_the_switch_is_respected(client, db, building):  # noqa: F811
    georgi = db.scalar(select(User).where(User.email == "georgi.fin@example.com"))
    building_id = building["condo"].building_id
    mail_service.outbox.clear()

    notify(db, {georgi.id}, building_id, Kind.CHAT_REACTION, {"author": "Мария", "emoji": "👍"})
    notify(db, {georgi.id}, building_id, Kind.ANNOUNCEMENT, {"author": "Мария", "text": "Спира водата"})
    db.commit()
    assert [m.to for m in mail_service.outbox] == ["georgi.fin@example.com"]
    mail_service.outbox.clear()

    prefs = client.get("/api/push/preferences", headers=building["owner"]).json()
    prefs["email"] = False
    assert client.put("/api/push/preferences", headers=building["owner"], json=prefs).status_code == 200
    notify(db, {georgi.id}, building_id, Kind.ANNOUNCEMENT, {"author": "Мария", "text": "Спира тока"})
    db.commit()
    assert mail_service.outbox == []

    # Unpaid fees come anyway.
    add_rule(client, building)
    late(db, 3)
    remind = client.post(f"/api/units/{building['unit']}/remind", headers=building["manager"])
    assert remind.status_code == 200
    [mail] = [m for m in mail_service.outbox if m.to == "georgi.fin@example.com"]
    assert "от Мария" in mail.text


def test_an_unconfirmed_address_gets_no_email(client, db, building):  # noqa: F811
    georgi = db.scalar(select(User).where(User.email == "georgi.fin@example.com"))
    georgi.email_verified_at = None
    db.commit()
    mail_service.outbox.clear()
    notify(db, {georgi.id}, building["condo"].building_id, Kind.ANNOUNCEMENT, {"text": "Здравейте"})
    db.commit()
    assert mail_service.outbox == []
