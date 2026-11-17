"""Profile changes against the real PostgreSQL test database; e-mails land in the test outbox."""

import re
from datetime import timedelta

from sqlalchemy import select

from app.auth import sessions
from app.auth.models import User
from app.buildings.models import ManagementMode
from app.db import utcnow
from app.mail.service import mail_service
from app.profile.models import ProfileChange
from app.seed import create_building, demo_user, make_manager, three_per_floor
from tests.conftest import MARIA, register_and_verify


def auth(client):
    s = register_and_verify(client)
    return {"Authorization": "Bearer " + s["accessToken"]}


def start(client, headers, kind="name", value="Ново Име", password=MARIA["password"]):
    return client.post(
        "/api/profile/changes", headers=headers, json={"kind": kind, "value": value, "password": password}
    )


def last_code() -> str:
    mails = [m for m in mail_service.outbox if "промяна" in m.subject]
    assert mails, "No profile code e-mail was sent"
    return re.search(r"\d{6}", mails[-1].text).group()


def test_name_needs_password_then_code_and_is_single_use(client, db):
    h = auth(client)
    assert start(client, h, password="wrong").status_code == 401
    r = start(client, h)
    assert r.status_code == 200
    assert "code" not in r.json() and r.json()["expiresAt"].endswith("Z")
    assert client.get("/api/profile", headers=h).json()["fullName"] == MARIA["fullName"]
    url = "/api/profile/changes/" + r.json()["id"] + "/confirm"
    code = last_code()
    stranger = demo_user(db, "stranger@example.com", "Друг човек")
    db.commit()
    token = sessions.create_session(db, stranger, None).access_token
    assert (
        client.post(url, headers={"Authorization": "Bearer " + token}, json={"code": code}).status_code == 400
    )
    assert client.post(url, headers=h, json={"code": code}).json() == {"signInRequired": False}
    assert client.get("/api/profile", headers=h).json()["fullName"] == "Ново Име"
    assert client.post(url, headers=h, json={"code": code}).status_code == 400


def test_phone_is_saved_with_password_only(client):
    h = auth(client)
    body = {"phone": "0035 988 812 3456", "password": MARIA["password"]}
    assert client.put("/api/profile/phone", headers=h, json={**body, "password": "bad"}).status_code == 401
    assert client.put("/api/profile/phone", headers=h, json={**body, "phone": "12345"}).status_code == 400
    assert client.put("/api/profile/phone", headers=h, json=body).status_code == 204
    assert client.get("/api/profile", headers=h).json()["phone"] == "+359888123456"
    assert client.put("/api/profile/phone", headers=h, json={**body, "phone": ""}).status_code == 204
    assert client.get("/api/profile", headers=h).json()["phone"] is None


def test_code_attempt_limit_resend_and_expiry(client, db):
    h = auth(client)
    r = start(client, h).json()
    url = "/api/profile/changes/" + r["id"]
    assert client.post(url + "/resend", headers=h).status_code == 429
    real = last_code()
    wrong = "111111" if real != "111111" else "222222"
    for _ in range(5):
        assert client.post(url + "/confirm", headers=h, json={"code": wrong}).status_code == 400
    assert client.post(url + "/confirm", headers=h, json={"code": real}).status_code == 400
    assert client.post(url + "/resend", headers=h).status_code == 400
    rec = db.get(ProfileChange, r["id"])
    assert rec.attempts == 5
    rec.attempts = 0
    rec.expires_at = utcnow() - timedelta(seconds=1)
    db.commit()
    assert client.post(url + "/confirm", headers=h, json={"code": real}).status_code == 400


def test_resend_invalidates_old_code_and_preserves_attempts(client, db):
    h = auth(client)
    r = start(client, h).json()
    old = last_code()
    rec = db.get(ProfileChange, r["id"])
    rec.created_at = utcnow() - timedelta(seconds=61)
    rec.attempts = 2
    db.commit()
    url = "/api/profile/changes/" + r["id"]
    assert client.post(url + "/resend", headers=h).status_code == 200
    db.refresh(rec)
    assert rec.attempts == 2
    new = last_code()
    if old != new:
        assert client.post(url + "/confirm", headers=h, json={"code": old}).status_code == 400
    assert client.post(url + "/confirm", headers=h, json={"code": new}).status_code == 200


def test_email_stays_until_verified_then_revokes_sessions(client):
    h = auth(client)
    assert start(client, h, "email", "broken").status_code == 400
    assert start(client, h, "phone", "+359888123456").status_code == 400  # phone has its own endpoint
    r = start(client, h, "email", "new@example.com")
    assert r.status_code == 200
    assert mail_service.outbox[-1].to == "new@example.com"
    assert client.get("/api/profile", headers=h).json()["email"] == MARIA["email"]
    confirm = client.post(
        "/api/profile/changes/" + r.json()["id"] + "/confirm", headers=h, json={"code": last_code()}
    )
    assert confirm.json() == {"signInRequired": True}
    assert client.get("/api/profile", headers=h).status_code == 401
    login = {"email": "new@example.com", "password": MARIA["password"]}
    assert client.post("/api/auth/login", json=login).status_code == 200
    assert any(m.to == MARIA["email"] and "променен" in m.subject for m in mail_service.outbox)


def test_password_revokes_sessions_and_pending_changes(client):
    h = auth(client)
    r = start(client, h).json()
    code = last_code()
    body = {
        "currentPassword": MARIA["password"],
        "newPassword": "new-password-123",
        "repeatPassword": "new-password-123",
    }
    bad = client.post("/api/profile/password", headers=h, json={**body, "currentPassword": "bad"})
    assert bad.status_code == 401
    assert client.post("/api/profile/password", headers=h, json=body).status_code == 204
    assert client.get("/api/profile", headers=h).status_code == 401
    s = client.post("/api/auth/login", json={"email": MARIA["email"], "password": body["newPassword"]}).json()
    h2 = {"Authorization": "Bearer " + s["accessToken"]}
    assert client.get("/api/profile", headers=h2).json()["passwordChangedAt"].endswith("Z")
    assert (
        client.post(
            "/api/profile/changes/" + r["id"] + "/confirm", headers=h2, json={"code": code}
        ).status_code
        == 400
    )
    assert any("Паролата" in m.subject for m in mail_service.outbox)


def test_preferences_are_scoped_and_important_cannot_be_disabled(client, db):
    h = auth(client)
    user = db.scalar(select(User).where(User.email == MARIA["email"]))
    condos = create_building(
        db,
        name="Тест",
        address="ул. Тест 1",
        city="София",
        mode=ManagementMode.TOGETHER,
        entrances={"А": three_per_floor(2)},
        codes={"*": "TEST1234"},
    )
    building = next(iter(condos.values())).building
    make_manager(db, user, next(iter(condos.values())))
    db.commit()
    url = "/api/profile/notifications/" + str(building.id)
    assert client.get(url, headers=h).json()["chat"]
    assert client.put(url, headers=h, json={"chat": False, "muteChat": True}).status_code == 200
    saved = client.get(url, headers=h).json()
    assert not saved["chat"] and saved["muteChat"]
    assert client.put(url, headers=h, json={"important": False}).status_code == 400
    assert client.put(url, headers=h, json={"chat": "yes"}).status_code == 400
    stranger = demo_user(db, "x@example.com", "Няма достъп")
    db.commit()
    s = sessions.create_session(db, stranger, None)
    assert client.get(url, headers={"Authorization": "Bearer " + s.access_token}).status_code == 404
    assert client.get("/api/profile").status_code == 401


def test_failed_delivery_does_not_create_pending_change(client, db, monkeypatch):
    h = auth(client)

    def fail(*_args, **_kwargs):
        raise OSError("offline")

    monkeypatch.setattr(mail_service, "send", fail)
    assert start(client, h).status_code == 503
    assert db.scalar(select(ProfileChange)) is None


def test_email_conflict_at_confirmation_is_safe(client, db):
    h = auth(client)
    r = start(client, h, "email", "taken-later@example.com").json()
    code = last_code()
    demo_user(db, "taken-later@example.com", "Друг")
    db.commit()
    result = client.post("/api/profile/changes/" + r["id"] + "/confirm", headers=h, json={"code": code})
    assert result.status_code == 409
    assert client.get("/api/profile", headers=h).json()["email"] == MARIA["email"]
