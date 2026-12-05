"""Tests run the real application against a real PostgreSQL test database.

Start the database first: `pnpm db:local` (or `pnpm db:up` with Docker).
TEST_DATABASE_URL picks the database; the default is the local homevolve_test.
"""

import os
import re

import pytest

# Configure before the app is imported: settings are read once.
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://homevolve:homevolve@localhost:5432/homevolve_test"
)
os.environ.setdefault("JWT_SECRET", "test-secret-test-secret-test-secret-123")
os.environ.setdefault("APP_WEB_URL", "http://localhost:5173")
os.environ.setdefault("CORS_ORIGINS", "http://localhost:5173")
os.environ["RATE_LIMIT_DISABLED"] = "true"

from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from alembic import command  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db import get_session_factory  # noqa: E402
from app.mail.service import mail_service  # noqa: E402
from app.main import app  # noqa: E402
from app.push import sender as push_sender  # noqa: E402
from app.rate_limit import limiter  # noqa: E402

MARIA = {
    "fullName": "Мария Иванова",
    "email": "maria@example.com",
    "password": "correct-horse-battery",
    "acceptedTerms": True,
}


@pytest.fixture(scope="session", autouse=True)
def migrated_database():
    """Applies the real migrations once, the same way production does."""
    config = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    config.set_main_option("script_location", os.path.join(os.path.dirname(__file__), "..", "alembic"))
    config.attributes["database_url"] = get_settings().database_url
    command.upgrade(config, "head")


@pytest.fixture(autouse=True)
def clean_state():
    """Every test starts with empty tables, an empty outbox and a fresh rate limiter."""
    with get_session_factory()() as db:
        db.execute(text("TRUNCATE TABLE email_tokens, sessions, users, buildings CASCADE"))
        db.commit()
    mail_service.outbox.clear()
    push_sender.outbox.clear()
    limiter.reset()


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def db():
    with get_session_factory()() as session:
        yield session


def last_verification_token() -> str:
    """Pulls the token out of the last confirmation e-mail, as a person clicking the link would."""
    mails = [m for m in mail_service.outbox if "Потвърди" in m.subject]
    assert mails, "No verification e-mail was sent"
    match = re.search(r"token=([\w%-]+)", mails[-1].text)
    assert match
    from urllib.parse import unquote

    return unquote(match.group(1))


def last_reset_code() -> str:
    mails = [m for m in mail_service.outbox if "Код" in m.subject]
    assert mails, "No reset e-mail was sent"
    match = re.search(r"(\d{6})", mails[-1].text)
    assert match
    return match.group(1)


def register_and_verify(client: TestClient) -> dict:
    assert client.post("/api/auth/register", json=MARIA).status_code == 201
    response = client.post("/api/auth/verify-email", json={"token": last_verification_token()})
    assert response.status_code == 200
    return response.json()
