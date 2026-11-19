"""Registration, sign-in, sessions, forgotten password, deletion and basic attack protection."""

from sqlalchemy import func, select

from app.auth import sessions
from app.auth.models import Session, User
from app.rate_limit import limiter
from tests.conftest import MARIA, last_reset_code, last_verification_token, register_and_verify


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# ── registration and e-mail confirmation ──


def test_register_creates_unverified_account_and_never_stores_the_password(client, db):
    response = client.post("/api/auth/register", json=MARIA)
    assert response.status_code == 201
    assert response.json()["email"] == MARIA["email"]
    assert isinstance(response.json()["waitToken"], str)

    user = db.scalar(select(User).where(User.email == MARIA["email"]))
    assert user.email_verified_at is None
    assert MARIA["password"] not in user.password_hash
    assert user.password_hash.startswith("$argon2id$")
    from app.mail.service import mail_service

    assert len(mail_service.outbox) == 1


def test_register_rejects_invalid_input_with_a_message_per_field(client):
    response = client.post("/api/auth/register", json={**MARIA, "email": "maria@abv", "password": "short"})
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "VALIDATION_FAILED"
    assert body["fields"]["email"] == "Невалиден имейл"
    assert body["fields"]["password"] == "Поне 8 символа"


def test_missing_fields_get_the_same_messages_as_the_app(client):
    response = client.post("/api/auth/register", json={})
    fields = response.json()["fields"]
    assert fields["fullName"] == "Въведи име и фамилия"
    assert fields["email"] == "Въведи имейл"
    assert fields["password"] == "Въведи парола"
    assert fields["acceptedTerms"] == "Нужно е съгласие с условията"


def test_unverified_account_cannot_sign_in(client):
    client.post("/api/auth/register", json=MARIA)
    response = client.post("/api/auth/login", json={"email": MARIA["email"], "password": MARIA["password"]})
    assert response.status_code == 403
    assert response.json()["code"] == "EMAIL_NOT_VERIFIED"


def test_verification_link_works_once(client):
    client.post("/api/auth/register", json=MARIA)
    token = last_verification_token()

    first = client.post("/api/auth/verify-email", json={"token": token})
    assert first.status_code == 200
    assert first.json()["user"]["emailVerified"] is True
    assert first.json()["accessToken"]

    second = client.post("/api/auth/verify-email", json={"token": token})
    assert second.status_code == 400
    assert second.json()["code"] == "TOKEN_INVALID"


def test_registering_device_is_signed_in_automatically_after_confirmation(client):
    wait_token = client.post("/api/auth/register", json=MARIA).json()["waitToken"]

    waiting = client.post("/api/auth/complete-registration", json={"waitToken": wait_token})
    assert waiting.status_code == 202
    assert waiting.content == b""

    client.post("/api/auth/verify-email", json={"token": last_verification_token()})
    done = client.post("/api/auth/complete-registration", json={"waitToken": wait_token})
    assert done.status_code == 200
    assert done.json()["user"]["email"] == MARIA["email"]

    # Single use: the same wait token cannot create a second session.
    again = client.post("/api/auth/complete-registration", json={"waitToken": wait_token})
    assert again.status_code == 400


def test_verified_email_cannot_be_registered_again(client):
    register_and_verify(client)
    response = client.post("/api/auth/register", json=MARIA)
    assert response.status_code == 409
    assert response.json()["code"] == "EMAIL_TAKEN"


def test_resend_answers_the_same_for_known_and_unknown_emails(client):
    from app.mail.service import mail_service

    client.post("/api/auth/register", json=MARIA)
    assert client.post("/api/auth/resend-verification", json={"email": MARIA["email"]}).status_code == 204
    assert (
        client.post("/api/auth/resend-verification", json={"email": "nobody@example.com"}).status_code == 204
    )
    assert len(mail_service.outbox) == 2


# ── login and sessions ──


def test_login_returns_the_profile(client):
    register_and_verify(client)
    login = client.post("/api/auth/login", json={"email": "Maria@Example.com", "password": MARIA["password"]})
    assert login.status_code == 200

    me = client.get("/api/auth/me", headers=bearer(login.json()["accessToken"]))
    assert me.status_code == 200
    body = me.json()
    assert body == {
        "id": body["id"],
        "email": MARIA["email"],
        "fullName": MARIA["fullName"],
        "emailVerified": True,
    }


def test_wrong_password_and_unknown_email_look_identical(client):
    register_and_verify(client)
    wrong = client.post("/api/auth/login", json={"email": MARIA["email"], "password": "wrong-password"})
    unknown = client.post(
        "/api/auth/login", json={"email": "nobody@example.com", "password": "wrong-password"}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert wrong.json()["code"] == "INVALID_CREDENTIALS"


def test_requests_without_a_valid_token_are_rejected(client):
    assert client.get("/api/auth/me").status_code == 401
    response = client.get("/api/auth/me", headers=bearer("not-a-token"))
    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHENTICATED"


def test_refresh_rotates_and_a_replayed_token_kills_the_session(client):
    first = register_and_verify(client)
    second = client.post("/api/auth/refresh", json={"refreshToken": first["refreshToken"]})
    assert second.status_code == 200
    assert second.json()["refreshToken"] != first["refreshToken"]

    # Replaying the old token looks like theft: the whole session dies.
    assert client.post("/api/auth/refresh", json={"refreshToken": first["refreshToken"]}).status_code == 401
    assert (
        client.post("/api/auth/refresh", json={"refreshToken": second.json()["refreshToken"]}).status_code
        == 401
    )
    assert client.get("/api/auth/me", headers=bearer(second.json()["accessToken"])).status_code == 401


def test_logout_ends_the_session_immediately(client):
    session = register_and_verify(client)
    assert client.post("/api/auth/logout", json={"refreshToken": session["refreshToken"]}).status_code == 204
    assert client.get("/api/auth/me", headers=bearer(session["accessToken"])).status_code == 401


# ── forgotten password ──


def test_reset_sets_a_new_password_and_signs_out_old_sessions(client):
    session = register_and_verify(client)
    assert client.post("/api/auth/forgot-password", json={"email": MARIA["email"]}).status_code == 204

    reset = client.post(
        "/api/auth/reset-password",
        json={"email": MARIA["email"], "code": last_reset_code(), "newPassword": "a-brand-new-password"},
    )
    assert reset.status_code == 204

    assert client.get("/api/auth/me", headers=bearer(session["accessToken"])).status_code == 401
    old = client.post("/api/auth/login", json={"email": MARIA["email"], "password": MARIA["password"]})
    assert old.status_code == 401
    new = client.post("/api/auth/login", json={"email": MARIA["email"], "password": "a-brand-new-password"})
    assert new.status_code == 200


def test_forgot_password_does_not_reveal_whether_an_email_exists(client):
    from app.mail.service import mail_service

    assert client.post("/api/auth/forgot-password", json={"email": "nobody@example.com"}).status_code == 204
    assert mail_service.outbox == []


def test_reset_code_locks_after_five_wrong_guesses(client):
    register_and_verify(client)
    client.post("/api/auth/forgot-password", json={"email": MARIA["email"]})
    code = last_reset_code()
    wrong_code = "000001" if code == "000000" else "000000"

    for _ in range(5):
        response = client.post(
            "/api/auth/reset-password",
            json={"email": MARIA["email"], "code": wrong_code, "newPassword": "a-brand-new-password"},
        )
        assert response.status_code == 400
    # Even the right code no longer works.
    response = client.post(
        "/api/auth/reset-password",
        json={"email": MARIA["email"], "code": code, "newPassword": "a-brand-new-password"},
    )
    assert response.status_code == 400


# ── account deletion ──


def test_account_is_deleted_only_with_the_correct_password(client, db):
    session = register_and_verify(client)
    headers = bearer(session["accessToken"])

    wrong = client.request("DELETE", "/api/auth/me", headers=headers, json={"password": "wrong-password"})
    assert wrong.status_code == 401
    right = client.request("DELETE", "/api/auth/me", headers=headers, json={"password": MARIA["password"]})
    assert right.status_code == 204

    assert db.scalar(select(func.count()).select_from(User)) == 0
    assert db.scalar(select(func.count()).select_from(Session)) == 0


# ── protection against common attacks ──


def test_sql_in_the_email_field_is_plain_invalid_input(client, db):
    register_and_verify(client)
    response = client.post("/api/auth/login", json={"email": "' OR 1=1 --", "password": "x"})
    assert response.status_code == 400
    assert db.scalar(select(func.count()).select_from(User)) == 1


def test_security_headers_are_sent_and_the_framework_is_hidden(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "x-powered-by" not in response.headers


def test_unknown_routes_use_the_shared_error_format(client):
    response = client.get("/api/nope")
    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"


def test_cors_allows_only_the_known_app_origin(client):
    allowed = client.options(
        "/api/auth/login",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"},
    )
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"
    other = client.options(
        "/api/auth/login",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert "access-control-allow-origin" not in other.headers


def test_a_burst_of_login_attempts_is_blocked(client, monkeypatch):
    monkeypatch.setattr("app.rate_limit.limiter_enabled", lambda: True)
    limiter.reset()
    statuses = [
        client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "guess"}).status_code
        for _ in range(12)
    ]
    assert all(status == 401 for status in statuses[:10])
    assert statuses[-1] == 429


def test_a_deleted_manager_leaves_the_records_the_building_needs(client, db):
    """§7.4: the account goes, roles end, names are hidden; ownership, money and protocols stay."""
    from app.auth.erasure import DELETED_USER
    from app.buildings.models import Condominium, CondominiumStatus, Membership, Person
    from app.cash.models import CashReceipt
    from app.community.models import Issue, Poll
    from app.meetings.models import Meeting
    from app.seed import seed, seed_cash, seed_community, seed_finance

    seed(db)
    seed_finance(db)
    seed_cash(db)
    seed_community(db)
    maria = db.scalar(select(User).where(User.email == "upravitel@example.com"))
    headers = bearer(sessions.create_session(db, maria, None).access_token)
    receipts = db.scalar(select(func.count()).select_from(CashReceipt))
    assert db.scalar(select(func.count()).select_from(Poll).where(Poll.created_by_id == maria.id)) > 0
    person_id = db.scalar(select(Person.id).where(Person.user_id == maria.id))

    deleted = client.request(
        "DELETE", "/api/auth/me", headers=headers, json={"password": "HomEvolve-Demo-2026"}
    )
    assert deleted.status_code == 204
    db.expire_all()

    assert db.scalar(select(User).where(User.email == "upravitel@example.com")) is None
    # Still the owner of ап. 7 in the house book, just without an account.
    person = db.get(Person, person_id)
    assert person.user_id is None and person.full_name == "Мария Петрова"
    # Her roles ended; „Липите“ Б and „Изгрев“ wait for a new manager.
    assert (
        db.scalar(
            select(func.count())
            .select_from(Membership)
            .where(Membership.person_id == person_id, Membership.ended_at.is_(None))
        )
        == 0
    )
    statuses = {c.status for c in db.scalars(select(Condominium)) if c.join_code in ("LIPITEB7", "IZGREV55")}
    assert statuses == {CondominiumStatus.AWAITING_MANAGER}
    # Copied names are hidden; money records are untouched.
    names = {p.created_by_name for p in db.scalars(select(Poll).where(Poll.created_by_id.is_(None)))}
    names |= {m.created_by_name for m in db.scalars(select(Meeting).where(Meeting.created_by_id.is_(None)))}
    names |= {i.author_name for i in db.scalars(select(Issue).where(Issue.author_id.is_(None)))}
    assert names == {DELETED_USER}
    assert db.scalar(select(func.count()).select_from(CashReceipt)) == receipts
