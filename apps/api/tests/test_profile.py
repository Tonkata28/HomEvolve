"""Profile security boundaries against real PostgreSQL; no external SMS or email."""

import re
from datetime import timedelta

from sqlalchemy import select

from app.auth import sessions
from app.auth.models import User
from app.buildings.models import ManagementMode
from app.db import utcnow
from app.mail.service import mail_service
from app.profile.models import ProfileChange
from app.profile.router import sms_outbox
from app.seed import create_building, demo_user, make_manager, three_per_floor
from tests.conftest import MARIA, register_and_verify


def auth(client):
    s = register_and_verify(client)
    return {"Authorization": "Bearer " + s["accessToken"]}


def start(client, headers, kind="phone", value="+359888123456", password=MARIA["password"]):
    return client.post(
        "/api/profile/changes", headers=headers, json={"kind": kind, "value": value, "password": password}
    )


def test_phone_requires_password_then_code_and_is_single_use(client, db):
    h = auth(client)
    sms_outbox.clear()
    assert start(client, h, password="wrong").status_code == 401
    assert not sms_outbox
    r = start(client, h)
    assert r.status_code == 200
    assert "code" not in r.json()
    assert client.get("/api/profile", headers=h).json()["phone"] is None
    url = "/api/profile/changes/" + r.json()["id"] + "/confirm"
    code = sms_outbox[-1][1]
    stranger = demo_user(db, "stranger@example.com", "Друг човек")
    db.commit()
    token = sessions.create_session(db, stranger, None).access_token
    assert (
        client.post(url, headers={"Authorization": "Bearer " + token}, json={"code": code}).status_code == 400
    )
    assert client.post(url, headers=h, json={"code": code}).status_code == 200
    p = client.get("/api/profile", headers=h).json()
    assert p["phone"] == "+359888123456" and p["phoneVerified"]
    assert client.post(url, headers=h, json={"code": code}).status_code == 400


def test_code_attempt_limit_resend_and_expiry(client, db):
    h = auth(client)
    r = start(client, h).json()
    url = "/api/profile/changes/" + r["id"]
    assert client.post(url + "/resend", headers=h).status_code == 429
    real = sms_outbox[-1][1]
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
    old = sms_outbox[-1][1]
    rec = db.get(ProfileChange, r["id"])
    rec.created_at = utcnow() - timedelta(seconds=61)
    rec.attempts = 2
    db.commit()
    url = "/api/profile/changes/" + r["id"]
    assert client.post(url + "/resend", headers=h).status_code == 200
    db.refresh(rec)
    assert rec.attempts == 2
    new = sms_outbox[-1][1]
    if old != new:
        assert client.post(url + "/confirm", headers=h, json={"code": old}).status_code == 400
    assert client.post(url + "/confirm", headers=h, json={"code": new}).status_code == 200


def test_email_stays_until_verified_then_revokes_sessions(client, db):
    h = auth(client)
    assert start(client, h, "email", "broken").status_code == 400
    r = start(client, h, "email", "new@example.com")
    assert r.status_code == 200
    assert client.get("/api/profile", headers=h).json()["email"] == MARIA["email"]
    code = re.search(r"\d{6}", mail_service.outbox[-1].text).group()
    assert (
        client.post(
            "/api/profile/changes/" + r.json()["id"] + "/confirm", headers=h, json={"code": code}
        ).status_code
        == 200
    )
    assert client.get("/api/profile", headers=h).status_code == 401
    assert (
        client.post(
            "/api/auth/login", json={"email": "new@example.com", "password": MARIA["password"]}
        ).status_code
        == 200
    )
    assert any(m.to == MARIA["email"] and "променен" in m.subject for m in mail_service.outbox)


def test_password_revokes_sessions_and_pending_changes(client, db):
    h = auth(client)
    r = start(client, h).json()
    body = {
        "currentPassword": MARIA["password"],
        "newPassword": "new-password-123",
        "repeatPassword": "new-password-123",
    }
    assert (
        client.post("/api/profile/password", headers=h, json={**body, "currentPassword": "bad"}).status_code
        == 401
    )
    assert client.post("/api/profile/password", headers=h, json=body).status_code == 204
    assert client.get("/api/profile", headers=h).status_code == 401
    s = client.post("/api/auth/login", json={"email": MARIA["email"], "password": body["newPassword"]}).json()
    h2 = {"Authorization": "Bearer " + s["accessToken"]}
    assert client.get("/api/profile", headers=h2).json()["passwordChangedAt"]
    assert (
        client.post(
            "/api/profile/changes/" + r["id"] + "/confirm", headers=h2, json={"code": sms_outbox[-1][1]}
        ).status_code
        == 400
    )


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
    condo = next(iter(condos.values()))
    building = condo.building
    make_manager(db, user, condo)
    db.commit()
    url = "/api/profile/notifications/" + str(building.id)
    assert client.get(url, headers=h).json()["chat"]
    assert client.put(url, headers=h, json={"chat": False, "muteChat": True}).status_code == 200
    assert not client.get(url, headers=h).json()["chat"]
    assert client.put(url, headers=h, json={"important": False}).status_code == 400
    stranger = demo_user(db, "x@example.com", "Няма достъп")
    db.commit()
    s = sessions.create_session(db, stranger, None)
    assert client.get(url, headers={"Authorization": "Bearer " + s.access_token}).status_code == 404
    assert client.get("/api/profile").status_code == 401


def test_name_is_saved_only_after_email_proof(client, db):
    h = auth(client)
    r = start(client, h, "name", "Ново Име").json()
    assert client.get("/api/profile", headers=h).json()["fullName"] == MARIA["fullName"]
    code = re.search(r"\d{6}", mail_service.outbox[-1].text).group()
    assert (
        client.post(
            "/api/profile/changes/" + r["id"] + "/confirm", headers=h, json={"code": code}
        ).status_code
        == 200
    )
    assert client.get("/api/profile", headers=h).json()["fullName"] == "Ново Име"


def test_production_sms_fails_closed_without_provider(client, db, monkeypatch):
    from app.config import get_settings

    h = auth(client)
    monkeypatch.setattr(get_settings(), "app_env", "production")
    assert start(client, h).status_code == 503
    assert db.scalar(select(ProfileChange)) is None
    assert client.get("/api/profile", headers=h).json()["phone"] is None


def test_failed_delivery_does_not_create_pending_change(client, db, monkeypatch):
    from app.profile import router

    h = auth(client)

    def fail(*_args):
        raise OSError("offline")

    monkeypatch.setattr(router, "send_code", fail)
    assert start(client, h).status_code == 503
    assert db.scalar(select(ProfileChange)) is None


def test_email_conflict_at_confirmation_is_safe(client, db):
    h = auth(client)
    r = start(client, h, "email", "taken-later@example.com").json()
    code = re.search(r"\d{6}", mail_service.outbox[-1].text).group()
    demo_user(db, "taken-later@example.com", "Друг")
    db.commit()
    result = client.post("/api/profile/changes/" + r["id"] + "/confirm", headers=h, json={"code": code})
    assert result.status_code == 409
    assert client.get("/api/profile", headers=h).json()["email"] == MARIA["email"]
