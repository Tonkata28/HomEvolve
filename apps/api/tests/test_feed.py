"""„Актуално“ on „Моите сгради“: built only from real fees, polls, meetings and announcements."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import Engine, event

from tests.test_finance import add_rule, building  # noqa: F401

URL = "/api/my-buildings/updates"


def kinds(client, headers) -> list[str]:
    return [row["kind"] for row in client.get(URL, headers=headers).json()]


def test_updates_show_what_needs_me_in_order(client, building):  # noqa: F811
    b = building
    # Nothing yet: an empty building gives an empty list, not made-up cards.
    assert client.get(URL, headers=b["owner"]).json() == []

    assert add_rule(client, b, cents=500).status_code == 201
    poll = client.post(
        f"/api/buildings/{b['building_id']}/polls",
        headers=b["manager"],
        json={"question": "Да сменим ли осветлението?", "options": ["Да", "Не"], "days": 7},
    ).json()
    url = f"/api/buildings/{b['building_id']}"
    meeting = {
        "kind": "GENERAL",
        "startsAt": (datetime.now(UTC) + timedelta(days=9)).isoformat(),
        "place": "Фоайе",
        "format": "IN_PERSON",
        "chair": "Мария",
        "agenda": ["Бюджет за 2027 г."],
    }
    assert client.post(f"{url}/meetings", headers=b["manager"], json=meeting).status_code == 201
    news = {"text": "Водата спира в четвъртък от 9 до 13 ч."}
    assert client.post(f"{url}/announcements", headers=b["manager"], json=news).status_code == 201

    rows = client.get(URL, headers=b["owner"]).json()
    assert [r["kind"] for r in rows] == ["DUE", "POLL", "MEETING", "ANNOUNCEMENT"]
    due, open_poll, upcoming, announcement = rows
    assert due["amountCents"] == 500 and due["buildingName"] == "Тестова" and not due["overdue"]
    assert open_poll["text"] == "Да сменим ли осветлението?"
    assert upcoming["meetingKind"] == "GENERAL"
    assert announcement["text"] == news["text"] and announcement["conversationId"]

    # After voting the poll no longer asks for attention.
    yes = poll["options"][0]["id"]
    client.post(f"/api/polls/{poll['id']}/vote", headers=b["owner"], json={"optionId": yes})
    assert kinds(client, b["owner"]) == ["DUE", "MEETING", "ANNOUNCEMENT"]

    # A tenant pays for the flat he lives in but does not vote; the manager owns nothing here.
    assert kinds(client, b["tenant"]) == ["DUE", "MEETING", "ANNOUNCEMENT"]
    assert kinds(client, b["manager"]) == ["MEETING", "ANNOUNCEMENT"]
    # Someone from outside learns nothing about the building.
    assert client.get(URL, headers=b["stranger"]).json() == []


def test_the_number_of_queries_does_not_grow(client, building):  # noqa: F811
    """One query per meeting or poll made the list take 2 to 4 seconds in production."""
    b = building
    url = f"/api/buildings/{b['building_id']}"
    queries: list[str] = []

    def count(conn, cursor, statement, *_):
        queries.append(statement)

    def read(who: str) -> int:
        queries.clear()
        assert client.get(URL, headers=b[who]).status_code == 200
        return len(queries)

    def fill(start: int, end: int) -> None:
        for day in range(start, end):
            meeting = {
                "kind": "GENERAL",
                "startsAt": (datetime.now(UTC) + timedelta(days=9 + day)).isoformat(),
                "place": "Фоайе",
                "format": "IN_PERSON",
                "chair": "Мария",
                "agenda": ["Бюджет", "Ремонт"],
            }
            assert client.post(f"{url}/meetings", headers=b["manager"], json=meeting).status_code == 201
            poll = {"question": f"Въпрос {day}?", "options": ["Да", "Не"], "days": 7}
            assert client.post(f"{url}/polls", headers=b["manager"], json=poll).status_code == 201

    assert add_rule(client, b, cents=500).status_code == 201
    fill(0, 1)
    event.listen(Engine, "before_cursor_execute", count)
    try:
        few = {who: read(who) for who in ("manager", "owner", "tenant")}
        fill(1, 6)
        many = {who: read(who) for who in ("manager", "owner", "tenant")}
    finally:
        event.remove(Engine, "before_cursor_execute", count)
    assert many == few
    assert max(many.values()) <= 25
