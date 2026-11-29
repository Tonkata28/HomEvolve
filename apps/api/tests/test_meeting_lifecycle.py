"""Completion, ordering, published history and role boundaries against PostgreSQL."""

from datetime import timedelta
from unittest.mock import AsyncMock
from uuid import UUID

import pytest

from app.db import utcnow
from app.meetings import rooms
from app.meetings.models import Meeting
from tests.test_meetings import answers, plan, to_past
from tests.test_meetings import b as building_fixture

b = building_fixture


def listed(client, b, who="owner"):
    response = client.get(f"/api/buildings/{b['building']}/meetings", headers=b[who])
    assert response.status_code == 200
    return response.json()


@pytest.mark.parametrize(
    "internal,ended,past,expected",
    [
        (False, False, False, True),
        (False, False, True, False),
        (True, False, False, True),
        (True, False, True, True),
        (True, True, False, False),
        (True, True, True, False),
    ],
)
def test_the_server_classifies_completion_for_every_member(client, db, b, internal, ended, past, expected):
    m = plan(client, b, **({"format": "ONLINE", "internalVideo": True} if internal else {})).json()
    row = db.get(Meeting, UUID(m["id"]))
    if past:
        row.starts_at = utcnow() - timedelta(hours=1)
    if ended:
        row.room_ended_at = utcnow()
    db.commit()
    for who in ("manager", "owner"):
        item = listed(client, b, who)[0]
        assert item["upcoming"] is expected
        assert item["canIntend"] is (expected and not past)
    if not expected:
        assert (
            client.put(
                f"/api/meetings/{m['id']}/intention", headers=b["owner"], json={"going": True}
            ).status_code
            == 409
        )


def test_all_future_meetings_remain_upcoming_and_history_has_its_own_order(client, db, b):
    later = plan(client, b, startsAt=(utcnow() + timedelta(days=8)).isoformat() + "Z").json()
    earlier = plan(client, b, startsAt=(utcnow() + timedelta(days=2)).isoformat() + "Z").json()
    old = plan(client, b).json()
    to_past(db, old["id"])
    cancelled = plan(client, b).json()
    assert client.post(f"/api/meetings/{cancelled['id']}/cancel", headers=b["manager"]).status_code == 200
    rows = listed(client, b)
    assert [m["id"] for m in rows if m["upcoming"]] == [earlier["id"], later["id"]]
    assert [m["id"] for m in rows if not m["upcoming"]] == [cancelled["id"], old["id"]]


def test_end_draft_and_publish_stay_in_history_and_the_draft_stays_private(client, db, b, monkeypatch):
    monkeypatch.setattr(rooms, "close_room", AsyncMock())
    m = plan(client, b, format="ONLINE", internalVideo=True).json()
    to_past(db, m["id"])
    root = f"/api/meetings/{m['id']}"
    assert client.post(root + "/room/end", headers=b["manager"]).status_code == 200
    assert not listed(client, b)[0]["upcoming"]
    saved = client.put(root + "/protocol", headers=b["manager"], json=answers(m))
    assert saved.status_code == 200 and not saved.json()["meeting"]["upcoming"]
    for who in ("owner", "manager"):
        assert not listed(client, b, who)[0]["upcoming"]
    assert listed(client, b)[0]["protocol"] is None
    assert client.get(root + "/protocol.pdf", headers=b["owner"]).status_code == 404
    published = client.post(root + "/protocol/publish", headers=b["manager"])
    assert published.status_code == 200
    assert listed(client, b)[0]["protocol"]["status"] == "PUBLISHED"
    assert not listed(client, b)[0]["upcoming"]
    assert client.get(root + "/protocol.pdf", headers=b["owner"]).content.startswith(b"%PDF")
    assert client.post(root + "/room/join", headers=b["owner"]).status_code == 409
    assert client.put(root + "/protocol", headers=b["manager"], json=answers(m)).status_code == 409
    assert client.post(root + "/cancel", headers=b["manager"]).status_code == 409
    assert client.post(root + "/protocol/publish", headers=b["manager"]).status_code == 200


def test_preparation_does_not_complete_a_future_meeting_and_live_video_must_end_before_publication(
    client, db, b
):
    m = plan(client, b, format="ONLINE", internalVideo=True).json()
    root = f"/api/meetings/{m['id']}"
    assert client.put(root + "/protocol", headers=b["manager"], json=answers(m)).status_code == 200
    assert listed(client, b)[0]["upcoming"]
    to_past(db, m["id"])
    assert listed(client, b)[0]["upcoming"]
    response = client.post(root + "/protocol/publish", headers=b["manager"])
    assert response.status_code == 409
    assert listed(client, b)[0]["upcoming"]


def test_cancelled_meeting_cannot_gain_new_minutes_or_be_published(client, b):
    m = plan(client, b).json()
    root = f"/api/meetings/{m['id']}"
    assert client.put(root + "/protocol", headers=b["manager"], json=answers(m)).status_code == 200
    assert client.post(root + "/cancel", headers=b["manager"]).status_code == 200
    assert client.post(root + "/cancel", headers=b["manager"]).status_code == 200
    assert client.put(root + "/protocol", headers=b["manager"], json=answers(m)).status_code == 409
    assert client.post(root + "/protocol/publish", headers=b["manager"]).status_code == 409
    assert not listed(client, b)[0]["upcoming"]


def test_provider_failure_does_not_keep_a_closed_meeting_upcoming(client, db, b, monkeypatch):
    monkeypatch.setattr(rooms, "close_room", AsyncMock(side_effect=TimeoutError()))
    m = plan(client, b, format="ONLINE", internalVideo=True).json()
    to_past(db, m["id"])
    assert client.post(f"/api/meetings/{m['id']}/room/end", headers=b["manager"]).status_code == 503
    assert not listed(client, b)[0]["upcoming"]
    assert client.post(f"/api/meetings/{m['id']}/room/join", headers=b["owner"]).status_code == 409
