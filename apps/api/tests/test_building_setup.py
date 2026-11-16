"""Creating a building (row 3) and inviting a manager for an entrance without one."""

import pytest

from app.auth import sessions
from app.buildings.schemas import iban_is_valid
from app.seed import demo_user

IBAN = "BG80 BNBG 9661 1020 3456 78"  # the example from the design; its check digits are valid


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def tokens(db):
    users = {
        "creator": demo_user(db, "creator@example.com", "Иван Петров Иванов"),
        "other": demo_user(db, "other@example.com", "Друг Човек"),
    }
    db.commit()
    return {key: sessions.create_session(db, user, None).access_token for key, user in users.items()}


def units(count: int, per_floor: int = 2, owners: dict[str, list[str]] | None = None) -> list[dict]:
    owners = owners or {}
    return [
        {"number": str(n), "floor": (n - 1) // per_floor + 1, "owners": owners.get(str(n), [])}
        for n in range(1, count + 1)
    ]


def payload(**changes) -> dict:
    body = {
        "name": "Сграда „Нова“",
        "city": "Пловдив",
        "address": "ул. Нова 1",
        "postalCode": "4000",
        "managementMode": "SEPARATE",
        "entrances": [
            {
                "name": "А",
                "floors": 3,
                "units": units(6, owners={"1": ["Здравко Айвазов"], "2": ["Калоян Киков", "Мария Кикова"]}),
            },
            {"name": "Б", "floors": 3, "units": units(6)},
        ],
        "managedEntrances": ["Б"],
        "myUnit": {"entrance": "А", "number": "2"},
        "bankAccount": {"holder": "ЕС ул. Нова 1, вх. Б", "iban": IBAN, "bankName": "ОББ"},
    }
    body.update(changes)
    return body


def test_iban_check_digits():
    assert iban_is_valid("BG80BNBG96611020345678")
    assert not iban_is_valid("BG81BNBG96611020345678")  # one digit off


def test_separate_entrances_each_get_a_code_and_only_mine_is_managed(client, tokens):
    response = client.post("/api/buildings", headers=bearer(tokens["creator"]), json=payload())
    assert response.status_code == 201
    body = response.json()
    rows = {row["name"]: row for row in body["entrances"]}
    assert set(rows) == {"А", "Б"}
    assert rows["Б"]["managedByMe"] is True
    assert rows["А"]["managedByMe"] is False
    assert rows["А"]["joinCode"] != rows["Б"]["joinCode"]

    # The new building is on "Моите сгради"; the apartment in entrance А waits for its manager.
    overview = client.get("/api/my-buildings", headers=bearer(tokens["creator"])).json()
    [building] = overview["buildings"]
    assert building["roles"] == [{"kind": "MANAGER", "entrance": "Б", "unit": None}]
    [request] = overview["requests"]
    assert (request["entrance"], request["unit"], request["role"]) == ("А", "2", "OWNER")

    # Residents can now join entrance Б with its code.
    found = client.post(
        "/api/join/lookup", headers=bearer(tokens["other"]), json={"code": rows["Б"]["joinCode"]}
    )
    assert found.status_code == 200
    assert found.json()["building"]["name"] == "Сграда „Нова“"


def test_apartment_in_a_managed_entrance_makes_an_owner_manager(client, tokens):
    body = payload(myUnit={"entrance": "Б", "number": "3"})
    assert client.post("/api/buildings", headers=bearer(tokens["creator"]), json=body).status_code == 201
    [building] = client.get("/api/my-buildings", headers=bearer(tokens["creator"])).json()["buildings"]
    kinds = sorted((r["kind"], r["entrance"], r["unit"]) for r in building["roles"])
    assert kinds == [("MANAGER", "Б", None), ("OWNER", "Б", "3")]


def test_together_means_one_code_for_the_whole_building(client, tokens):
    body = payload(managementMode="TOGETHER", managedEntrances=[], myUnit=None)
    response = client.post("/api/buildings", headers=bearer(tokens["creator"]), json=body)
    assert response.status_code == 201
    [row] = response.json()["entrances"]
    assert row["name"] == "" and row["managedByMe"] is True
    lookup = client.post("/api/join/lookup", headers=bearer(tokens["other"]), json={"code": row["joinCode"]})
    assert [e["name"] for e in lookup.json()["entrances"]] == ["А", "Б"]


def test_invalid_input_is_reported_per_field(client, tokens):
    body = payload(
        name=" ",
        postalCode="40",
        bankAccount={"holder": "", "iban": "BG81BNBG96611020345678", "bankName": "ОББ"},
    )
    response = client.post("/api/buildings", headers=bearer(tokens["creator"]), json=body)
    assert response.status_code == 400
    fields = response.json()["fields"]
    assert fields["name"] == "Въведи име на сградата"
    assert fields["postalCode"] == "Пощенският код е 4 цифри"
    assert fields["bankAccount.holder"] == "Въведи титуляря"
    assert fields["bankAccount.iban"] == "Невалиден IBAN"


def test_separate_without_a_managed_entrance_is_refused(client, tokens):
    response = client.post(
        "/api/buildings", headers=bearer(tokens["creator"]), json=payload(managedEntrances=[])
    )
    assert response.status_code == 400
    assert "managedEntrances" in response.json()["fields"]


def test_nothing_is_saved_when_creation_fails(client, tokens):
    body = payload(myUnit={"entrance": "А", "number": "99"})
    assert client.post("/api/buildings", headers=bearer(tokens["creator"]), json=body).status_code == 400
    overview = client.get("/api/my-buildings", headers=bearer(tokens["creator"])).json()
    assert overview == {"buildings": [], "requests": []}


def test_a_manager_invite_works_once(client, tokens):
    created = client.post("/api/buildings", headers=bearer(tokens["creator"]), json=payload()).json()
    entrance_a = next(row for row in created["entrances"] if row["name"] == "А")

    # Only someone who manages in this building may invite.
    path = f"/api/condominiums/{entrance_a['condominiumId']}/manager-invites"
    assert client.post(path, headers=bearer(tokens["other"])).status_code == 404
    invite = client.post(path, headers=bearer(tokens["creator"]))
    assert invite.status_code == 201
    token = invite.json()["url"].rsplit("/", 1)[1]

    info = client.get(f"/api/manager-invites/{token}", headers=bearer(tokens["other"]))
    assert info.json()["entrances"] == ["А"]
    accept = client.post(f"/api/manager-invites/{token}/accept", headers=bearer(tokens["other"]))
    assert accept.status_code == 204

    [building] = client.get("/api/my-buildings", headers=bearer(tokens["other"])).json()["buildings"]
    assert building["roles"] == [{"kind": "MANAGER", "entrance": "А", "unit": None}]

    # The same link does not work a second time, and the entrance needs no new invite.
    again = client.post(f"/api/manager-invites/{token}/accept", headers=bearer(tokens["creator"]))
    assert again.status_code == 400
    assert client.post(path, headers=bearer(tokens["creator"])).status_code == 409

    # The new manager now sees the pending request for apartment А 2.
    incoming = client.get("/api/join-requests/incoming", headers=bearer(tokens["other"])).json()
    assert [(r["entrance"], r["unit"]) for r in incoming] == [("А", "2")]


def test_house_book_owners_are_separate_people_without_accounts(client, tokens, db):
    from sqlalchemy import func, select

    from app.buildings.models import Ownership, Person

    assert client.post("/api/buildings", headers=bearer(tokens["creator"]), json=payload()).status_code == 201
    # Здравко + the two co-owners of apartment 2; the creator's own apartment is a request, not an owner yet.
    assert db.scalar(select(func.count()).select_from(Person).where(Person.user_id.is_(None))) == 3
    assert db.scalar(select(func.count()).select_from(Ownership)) == 3
