"""Admission, scheduling and lifecycle; external video calls are mocked, never charged."""

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import jwt
import pytest
from pydantic import SecretStr

from app.config import get_settings
from app.meetings import rooms
from tests.test_meetings import b as building_fixture
from tests.test_meetings import plan

b = building_fixture

START = datetime(2026, 12, 8, 16)  # 18:00 in Sofia


@pytest.fixture
def video_config(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "livekit_url", "wss://test.livekit.invalid")
    monkeypatch.setattr(settings, "livekit_api_key", SecretStr("test-api-key"))
    monkeypatch.setattr(settings, "livekit_api_secret", SecretStr("test-video-secret-32-characters-long"))
    monkeypatch.setattr(rooms, "ensure_room", AsyncMock())
    monkeypatch.setattr(rooms, "close_room", AsyncMock())


@pytest.fixture
def meeting(client, b, monkeypatch):
    from app.meetings import service

    monkeypatch.setattr(service, "utcnow", lambda: START - timedelta(days=1))
    response = plan(
        client, b, format="ONLINE", internalVideo=True, startsAt=START.replace(tzinfo=UTC).isoformat()
    )
    assert response.status_code == 201
    return response.json()


def url(m):
    return f"/api/meetings/{m['id']}/room"


def clock(monkeypatch, instant):
    monkeypatch.setattr(rooms, "utcnow", lambda: instant)


@pytest.mark.parametrize(
    "seconds,allowed,state",
    [(3601, False, "SCHEDULED"), (3600, True, "WAITING"), (3599, True, "WAITING"), (0, True, "WAITING")],
)
def test_one_hour_boundary_is_enforced_by_the_server(
    client, b, meeting, video_config, monkeypatch, seconds, allowed, state
):  # noqa: F811
    clock(monkeypatch, START - timedelta(seconds=seconds))
    status = client.get(url(meeting), headers=b["owner"]).json()
    assert status["state"] == state and status["canJoin"] is allowed
    assert status["opensAt"] == "2026-12-08T15:00:00Z"
    response = client.post(url(meeting) + "/join", headers=b["owner"])
    assert response.status_code == (200 if allowed else 409)
    assert response.headers.get("cache-control") == "no-store" if allowed else True
    assert rooms.ensure_room.await_count == int(allowed)


def test_only_current_members_can_enter_and_no_admin_grant_is_leaked(
    client, b, meeting, video_config, monkeypatch
):  # noqa: F811
    clock(monkeypatch, START)
    assert client.get(url(meeting), headers=b["stranger"]).status_code == 404
    assert client.post(url(meeting) + "/join", headers=b["stranger"]).status_code == 404
    assert client.post(url(meeting) + "/join").status_code == 401
    session = client.post(url(meeting) + "/join", headers=b["owner"]).json()
    claims = jwt.decode(session["token"], "test-video-secret-32-characters-long", algorithms=["HS256"])
    assert uuid.UUID(claims["sub"])
    assert claims["name"] == "Георги Петров"
    assert claims["video"]["room"] == f"homevolve-meeting-{meeting['id']}"
    assert claims["video"]["roomAdmin"] is False
    assert claims["video"]["canPublishSources"] == ["camera", "microphone"]
    assert claims["video"]["canPublishData"] is False
    assert claims["exp"] - claims["nbf"] == 60
    assert "apiSecret" not in session


def test_start_and_end_are_organizer_actions_and_never_restart_a_closed_room(
    client, b, meeting, video_config, monkeypatch
):  # noqa: F811
    clock(monkeypatch, START - timedelta(minutes=1))
    assert client.post(url(meeting) + "/start", headers=b["manager"]).status_code == 409
    clock(monkeypatch, START)
    assert client.post(url(meeting) + "/start", headers=b["owner"]).status_code == 403
    started = client.post(url(meeting) + "/start", headers=b["manager"]).json()
    assert started["state"] == "LIVE"
    assert (
        client.post(url(meeting) + "/start", headers=b["manager"]).json()["startedAt"] == started["startedAt"]
    )
    assert client.post(url(meeting) + "/end", headers=b["owner"]).status_code == 403
    ended = client.post(url(meeting) + "/end", headers=b["manager"])
    assert ended.status_code == 200 and ended.json()["state"] == "ENDED"
    rooms.close_room.assert_awaited_once()
    assert client.post(url(meeting) + "/join", headers=b["owner"]).status_code == 409
    assert client.post(url(meeting) + "/start", headers=b["manager"]).status_code == 409
    assert client.post(url(meeting) + "/end", headers=b["manager"]).status_code == 200


def test_cancellation_also_closes_the_video_room(client, b, meeting, video_config, monkeypatch):  # noqa: F811
    clock(monkeypatch, START)
    response = client.post(f"/api/meetings/{meeting['id']}/cancel", headers=b["manager"])
    assert response.status_code == 200
    rooms.close_room.assert_awaited_once()
    assert client.get(url(meeting), headers=b["owner"]).json()["state"] == "CANCELLED"
    assert client.post(url(meeting) + "/join", headers=b["owner"]).status_code == 409


def test_missing_configuration_and_provider_failure_do_not_issue_credentials(
    client, b, meeting, video_config, monkeypatch
):  # noqa: F811
    clock(monkeypatch, START)
    monkeypatch.setattr(get_settings(), "livekit_api_secret", SecretStr(""))
    status = client.get(url(meeting), headers=b["owner"]).json()
    assert not status["configured"] and not status["canJoin"]
    assert client.post(url(meeting) + "/join", headers=b["owner"]).status_code == 503
    monkeypatch.setattr(
        get_settings(), "livekit_api_secret", SecretStr("test-video-secret-32-characters-long")
    )
    rooms.ensure_room.side_effect = TimeoutError()
    response = client.post(url(meeting) + "/join", headers=b["owner"])
    assert response.status_code == 503 and "token" not in response.json()


def test_ending_denies_new_entries_even_if_provider_is_temporarily_unreachable(
    client, b, meeting, video_config, monkeypatch
):  # noqa: F811
    clock(monkeypatch, START)
    rooms.close_room.side_effect = TimeoutError()
    assert client.post(url(meeting) + "/end", headers=b["manager"]).status_code == 503
    assert client.post(url(meeting) + "/join", headers=b["owner"]).status_code == 409
    rooms.close_room.side_effect = None
    assert client.post(url(meeting) + "/end", headers=b["manager"]).status_code == 200


def test_external_links_are_preserved_and_do_not_gain_an_internal_room(client, b, video_config):  # noqa: F811
    old = plan(client, b, format="ONLINE", onlineUrl="https://example.com/meeting").json()
    assert not old["internalVideo"]
    assert client.get(url(old), headers=b["owner"]).status_code == 404
    bad = plan(client, b, format="ONLINE", internalVideo=True, onlineUrl="https://example.com/meeting")
    assert bad.status_code == 400


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_simultaneous_join_and_end_do_not_block_the_server_loop(b, meeting, video_config, monkeypatch):  # noqa: F811
    import asyncio
    import threading

    from httpx import ASGITransport, AsyncClient
    from sqlalchemy import text

    from app.db import get_db, get_session_factory
    from app.main import app

    clock(monkeypatch, START)
    entered = threading.Event()

    async def slow_provider(_):
        entered.set()
        await asyncio.sleep(0.2)

    monkeypatch.setattr(rooms, "ensure_room", slow_provider)

    def bounded_db():
        with get_session_factory()() as db:
            db.execute(text("SET lock_timeout = '1500ms'"))
            yield db

    app.dependency_overrides[get_db] = bounded_db
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://testserver"
        ) as http:
            joining = asyncio.create_task(http.post(url(meeting) + "/join", headers=b["owner"]))
            async with asyncio.timeout(2):
                while not entered.is_set():
                    await asyncio.sleep(0.005)
            ending = asyncio.create_task(http.post(url(meeting) + "/end", headers=b["manager"]))
            await asyncio.sleep(0.02)
            assert (await asyncio.wait_for(http.get("/api/health"), timeout=0.5)).status_code == 200
            joined, ended = await asyncio.gather(joining, ending)
            assert joined.status_code == 200
            assert ended.status_code == 200
            assert (await http.post(url(meeting) + "/join", headers=b["owner"])).status_code == 409
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_room_polling_accounts_on_one_ip_have_independent_budgets(
    client, b, meeting, video_config, monkeypatch
):  # noqa: F811
    from app.rate_limit import limiter

    clock(monkeypatch, START)
    limiter.reset()
    monkeypatch.setattr("app.rate_limit.limiter_enabled", lambda: True)
    # Both users share TestClient's source address. Their combined polling exceeds 120.
    for _ in range(65):
        for role in ("manager", "owner"):
            assert client.get(url(meeting), headers=b[role]).status_code == 200
    # A user still cannot flood the service or borrow another user's remaining budget.
    for _ in range(55):
        assert client.get(url(meeting), headers=b["manager"]).status_code == 200
    assert client.get(url(meeting), headers=b["manager"]).status_code == 429
    assert client.get(url(meeting), headers=b["owner"]).status_code == 200
    assert client.get(url(meeting), headers=b["stranger"]).status_code in (403, 404)
