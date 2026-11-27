"""My buildings, joining with a code, and who may approve a request."""

import pytest

from app.auth import sessions
from app.buildings.models import ManagementMode
from app.seed import create_building, demo_user, find_unit, make_manager, make_owner, three_per_floor


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def world(db):
    """One building with two separately managed entrances, a manager for each, one owner."""
    condos = create_building(
        db,
        name="Сграда „Тест“",
        address="ул. Тестова 1",
        city="София",
        mode=ManagementMode.SEPARATE,
        entrances={"А": three_per_floor(6), "Б": three_per_floor(6)},
        codes={"А": "TESTAAAA", "Б": "TESTBBBB"},
    )
    users = {
        "manager_a": demo_user(db, "manager.a@example.com", "Управител А"),
        "manager_b": demo_user(db, "manager.b@example.com", "Управител Б"),
        "owner": demo_user(db, "owner@example.com", "Собственик"),
        "newcomer": demo_user(db, "new@example.com", "Нов човек"),
        "stranger": demo_user(db, "stranger@example.com", "Външен"),
    }
    make_manager(db, users["manager_a"], condos["А"])
    make_manager(db, users["manager_b"], condos["Б"])
    make_owner(db, users["owner"], find_unit(db, condos["А"], "А", "4"))
    db.commit()
    tokens = {key: sessions.create_session(db, user, None).access_token for key, user in users.items()}
    units = {
        "A1": find_unit(db, condos["А"], "А", "1").id,
        "A4": find_unit(db, condos["А"], "А", "4").id,
        "B1": find_unit(db, condos["Б"], "Б", "1").id,
    }
    return {"tokens": tokens, "units": units}


def as_(world, who):
    return bearer(world["tokens"][who])


def join(client, world, who, role, *unit_keys, code="TESTAAAA"):
    return client.post(
        "/api/join-requests",
        headers=as_(world, who),
        json={"code": code, "role": role, "unitIds": [str(world["units"][k]) for k in unit_keys]},
    )


# ── finding a building ──


def test_a_new_person_has_no_buildings(client, world):
    body = client.get("/api/my-buildings", headers=as_(world, "newcomer")).json()
    assert body == {"buildings": [], "requests": []}


def test_lookup_finds_the_building_and_its_apartments_but_no_people(client, world):
    response = client.post("/api/join/lookup", headers=as_(world, "newcomer"), json={"code": " testaaaa "})
    assert response.status_code == 200
    body = response.json()
    assert body["building"]["name"] == "Сграда „Тест“"
    assert [e["name"] for e in body["entrances"]] == ["А"]  # only the entrance this code belongs to
    assert [u["number"] for u in body["entrances"][0]["units"]] == ["1", "2", "3", "4", "5", "6"]
    assert "Собственик" not in response.text  # the owner's name is never revealed


def test_wrong_code_has_its_own_error(client, world):
    response = client.post("/api/join/lookup", headers=as_(world, "newcomer"), json={"code": "NOPE1234"})
    assert response.status_code == 404
    assert response.json()["code"] == "JOIN_CODE_NOT_FOUND"


def test_lookup_requires_sign_in(client, world):
    assert client.post("/api/join/lookup", json={"code": "TESTAAAA"}).status_code == 401


# ── asking to join ──


def test_owner_request_is_shown_as_waiting(client, world):
    response = join(client, world, "newcomer", "OWNER", "A1")
    assert response.status_code == 201

    overview = client.get("/api/my-buildings", headers=as_(world, "newcomer")).json()
    assert overview["buildings"] == []
    [request] = overview["requests"]
    assert request["status"] == "PENDING"
    assert (request["entrance"], request["unit"], request["role"]) == ("А", "1", "OWNER")


def test_an_owner_may_ask_for_several_units_a_tenant_for_one(client, world):
    assert join(client, world, "newcomer", "OWNER", "A1", "A4").status_code == 201
    response = join(client, world, "stranger", "TENANT", "A1", "A4")
    assert response.status_code == 400
    assert response.json()["fields"]["unitIds"] == "Избери един обект"


def test_the_same_request_cannot_be_sent_twice(client, world):
    assert join(client, world, "newcomer", "OWNER", "A1").status_code == 201
    again = join(client, world, "newcomer", "OWNER", "A1")
    assert again.status_code == 409
    assert again.json()["code"] == "REQUEST_EXISTS"


def test_units_of_another_entrance_cannot_be_requested_with_this_code(client, world):
    # B1 belongs to entrance Б, which has its own code and its own manager.
    assert join(client, world, "newcomer", "OWNER", "B1").status_code == 404


def test_a_request_can_be_cancelled_by_its_author_only(client, world):
    [request] = join(client, world, "newcomer", "OWNER", "A1").json()
    path = f"/api/join-requests/{request['id']}"
    assert client.delete(path, headers=as_(world, "stranger")).status_code == 404
    assert client.delete(path, headers=as_(world, "newcomer")).status_code == 204
    assert client.get("/api/my-buildings", headers=as_(world, "newcomer")).json()["requests"] == []


# ── approving ──


def test_the_entrance_manager_approves_an_owner_and_the_building_appears(client, world):
    [request] = join(client, world, "newcomer", "OWNER", "A1").json()

    incoming = client.get("/api/join-requests/incoming", headers=as_(world, "manager_a")).json()
    assert [r["id"] for r in incoming] == [request["id"]]
    assert incoming[0]["fullName"] == "Нов човек"

    approve = client.post(f"/api/join-requests/{request['id']}/approve", headers=as_(world, "manager_a"))
    assert approve.status_code == 204

    overview = client.get("/api/my-buildings", headers=as_(world, "newcomer")).json()
    assert overview["requests"] == []
    [building] = overview["buildings"]
    assert building["roles"] == [{"kind": "OWNER", "entrance": "А", "unit": "1"}]


def test_a_manager_of_another_entrance_cannot_see_or_decide(client, world):
    [request] = join(client, world, "newcomer", "OWNER", "A1").json()
    assert client.get("/api/join-requests/incoming", headers=as_(world, "manager_b")).json() == []
    response = client.post(f"/api/join-requests/{request['id']}/approve", headers=as_(world, "manager_b"))
    assert response.status_code == 404  # not "forbidden": the id reveals nothing


def test_a_tenant_is_approved_by_the_owner_of_the_unit_not_the_manager(client, world):
    [request] = join(client, world, "newcomer", "TENANT", "A4").json()
    path = f"/api/join-requests/{request['id']}"

    assert client.post(f"{path}/approve", headers=as_(world, "manager_a")).status_code == 404
    assert client.post(f"{path}/approve", headers=as_(world, "owner")).status_code == 204

    [building] = client.get("/api/my-buildings", headers=as_(world, "newcomer")).json()["buildings"]
    assert building["roles"] == [{"kind": "TENANT", "entrance": "А", "unit": "4"}]


def test_a_tenant_of_a_unit_without_registered_owner_is_approved_by_the_manager(client, world):
    [request] = join(client, world, "newcomer", "TENANT", "A1").json()
    response = client.post(f"/api/join-requests/{request['id']}/approve", headers=as_(world, "manager_a"))
    assert response.status_code == 204


def test_a_rejected_request_cannot_be_approved_later(client, world):
    [request] = join(client, world, "newcomer", "OWNER", "A1").json()
    path = f"/api/join-requests/{request['id']}"
    assert client.post(f"{path}/reject", headers=as_(world, "manager_a")).status_code == 204
    again = client.post(f"{path}/approve", headers=as_(world, "manager_a"))
    assert again.status_code == 409
    assert again.json()["code"] == "REQUEST_NOT_PENDING"
    assert client.get("/api/my-buildings", headers=as_(world, "newcomer")).json()["buildings"] == []


def test_someone_already_linked_to_a_unit_cannot_ask_for_it_again(client, world):
    response = join(client, world, "owner", "OWNER", "A4")
    assert response.status_code == 409
    assert response.json()["code"] == "ALREADY_JOINED"


def test_managers_see_their_role_with_the_entrance(client, world):
    [building] = client.get("/api/my-buildings", headers=as_(world, "manager_a")).json()["buildings"]
    assert building["roles"] == [{"kind": "MANAGER", "entrance": "А", "unit": None}]


def test_demo_data_can_be_created_twice_without_harm(db):
    from app.seed import seed

    assert seed(db) is True
    assert seed(db) is False


# ── building home ──


def test_building_home_shows_management_only_to_managers(client, world):
    buildings = client.get("/api/my-buildings", headers=as_(world, "manager_a")).json()["buildings"]
    building_id = buildings[0]["id"]
    join(client, world, "newcomer", "OWNER", "A1")

    home = client.get(f"/api/buildings/{building_id}/home", headers=as_(world, "manager_a")).json()
    management = home["management"]
    assert management["pendingRequests"] == 1
    assert management["owners"] == 1  # the owner of А 4
    entrances = {e["name"]: e for e in management["entrances"]}
    assert entrances["А"]["managedByMe"] is True and entrances["А"]["joinCode"] == "TESTAAAA"
    assert entrances["Б"]["managedByMe"] is False and entrances["Б"]["joinCode"] is None

    owner_home = client.get(f"/api/buildings/{building_id}/home", headers=as_(world, "owner")).json()
    assert owner_home["management"] is None
    assert owner_home["roles"] == [{"kind": "OWNER", "entrance": "А", "unit": "4"}]


def test_building_home_is_hidden_from_strangers(client, world):
    buildings = client.get("/api/my-buildings", headers=as_(world, "manager_a")).json()["buildings"]
    response = client.get(f"/api/buildings/{buildings[0]['id']}/home", headers=as_(world, "stranger"))
    assert response.status_code == 404


def test_nobody_approves_their_own_request_not_even_a_manager(client, world):
    """A manager could otherwise make themselves the owner of any apartment in the entrance."""
    [own] = join(client, world, "manager_a", "OWNER", "A1").json()
    path = f"/api/join-requests/{own['id']}/approve"
    assert client.post(path, headers=as_(world, "manager_a")).status_code == 404
    assert client.get("/api/join-requests/incoming", headers=as_(world, "manager_a")).json() == []
    overview = client.get("/api/my-buildings", headers=as_(world, "manager_a")).json()
    assert [r["status"] for r in overview["requests"]] == ["PENDING"]


def test_an_owner_from_the_house_book_is_linked_not_added_twice(client, db, world):
    from sqlalchemy import select

    from app.buildings.models import Ownership, Person

    # Ап. 1 is in the house book as "Нов Човек" (other spelling), who has no account yet.
    book = Person(full_name="нов  ЧОВЕК")
    db.add(book)
    db.flush()
    db.add(Ownership(unit_id=world["units"]["A1"], person_id=book.id))
    db.commit()

    [request] = join(client, world, "newcomer", "OWNER", "A1").json()
    [shown] = client.get("/api/join-requests/incoming", headers=as_(world, "manager_a")).json()
    assert shown["houseBookOwners"] == ["нов  ЧОВЕК"] and shown["matchesHouseBook"] is True
    client.post(f"/api/join-requests/{request['id']}/approve", headers=as_(world, "manager_a"))

    db.expire_all()
    owners = db.scalars(
        select(Person)
        .join(Ownership)
        .where(Ownership.unit_id == world["units"]["A1"], Ownership.ended_at.is_(None))
    ).all()
    assert [p.id for p in owners] == [book.id] and owners[0].user_id is not None


def test_a_different_name_is_shown_and_added_as_a_co_owner(client, db, world):
    from app.buildings.models import Ownership, Person

    book = Person(full_name="Иван Петров")
    db.add(book)
    db.flush()
    db.add(Ownership(unit_id=world["units"]["A1"], person_id=book.id))
    db.commit()
    [request] = join(client, world, "newcomer", "OWNER", "A1").json()
    [shown] = client.get("/api/join-requests/incoming", headers=as_(world, "manager_a")).json()
    assert shown["houseBookOwners"] == ["Иван Петров"] and shown["matchesHouseBook"] is False
    client.post(f"/api/join-requests/{request['id']}/approve", headers=as_(world, "manager_a"))
    db.expire_all()
    assert db.query(Ownership).filter_by(unit_id=world["units"]["A1"], ended_at=None).count() == 2


# ── deleting a building ──


def test_a_manager_of_one_entrance_cannot_delete_the_whole_building(client, world):
    path = "/api/buildings/{}".format(
        client.get("/api/my-buildings", headers=as_(world, "manager_a")).json()["buildings"][0]["id"]
    )
    body = {"password": "HomEvolve-Demo-2026"}
    assert client.request("DELETE", path, headers=as_(world, "manager_a"), json=body).status_code == 403
    assert client.request("DELETE", path, headers=as_(world, "owner"), json=body).status_code == 403
    assert client.request("DELETE", path, headers=as_(world, "stranger"), json=body).status_code == 404


def test_the_manager_deletes_a_building_and_everybody_loses_it_but_the_money_stays(client, db, monkeypatch):
    from datetime import timedelta

    from sqlalchemy import func, select

    from app.auth.models import User
    from app.buildings.models import Building, Condominium, Membership, Ownership
    from app.finance.charges import generate_current_month, this_month
    from app.finance.models import Charge, JournalEntry
    from app.seed import seed, seed_finance

    seed(db)
    seed_finance(db)
    izgrev = db.scalar(select(Building).where(Building.name == "Блок „Изгрев“"))
    maria = db.scalar(select(User).where(User.email == "upravitel@example.com"))
    georgi = db.scalar(select(User).where(User.email == "sobstvenik@example.com"))
    manager, owner = (
        bearer(sessions.create_session(db, maria, None).access_token),
        bearer(sessions.create_session(db, georgi, None).access_token),
    )
    journal = db.scalar(select(func.count()).select_from(JournalEntry))
    path = f"/api/buildings/{izgrev.id}"

    wrong = client.request("DELETE", path, headers=manager, json={"password": "wrong-password"})
    assert wrong.status_code == 401
    assert (
        client.request("DELETE", path, headers=manager, json={"password": "HomEvolve-Demo-2026"}).status_code
        == 204
    )

    # Gone for everybody: the list, the start screen, the join code.
    for headers in (manager, owner):
        names = [b["name"] for b in client.get("/api/my-buildings", headers=headers).json()["buildings"]]
        assert "Блок „Изгрев“" not in names
        assert client.get(f"{path}/home", headers=headers).status_code == 404
    assert client.post("/api/join/lookup", headers=owner, json={"code": "IZGREV55"}).status_code == 404
    # The owner is told; the manager who did it is not.
    bell = client.get("/api/notifications", headers=owner).json()["items"]
    assert [n["params"]["buildingName"] for n in bell if n["kind"] == "BUILDING_DELETED"] == ["Блок „Изгрев“"]

    # History stays, ended now; the journal is untouched; nothing new is charged.
    db.expire_all()
    assert db.get(Building, izgrev.id).deleted_at is not None
    condos = list(db.scalars(select(Condominium.id).where(Condominium.building_id == izgrev.id)))
    assert not db.scalar(
        select(func.count())
        .select_from(Membership)
        .where(Membership.condominium_id.in_(condos), Membership.ended_at.is_(None))
    )
    assert (
        db.scalar(
            select(func.count())
            .select_from(Ownership)
            .where(
                Ownership.ended_at.is_(None),
                Ownership.unit_id.in_(select(Charge.unit_id).where(Charge.condominium_id.in_(condos))),
            )
        )
        == 0
    )
    assert db.scalar(select(func.count()).select_from(JournalEntry)) == journal
    # Start-up charging for next month: other buildings get charges, the deleted one does not.
    from app.finance import charges

    upcoming = (this_month() + timedelta(days=32)).replace(day=1)
    monkeypatch.setattr(charges, "this_month", lambda: upcoming)
    generate_current_month(db)
    future = select(func.count()).select_from(Charge).where(Charge.period == upcoming)
    assert db.scalar(future) > 0
    assert db.scalar(future.where(Charge.condominium_id.in_(condos))) == 0


def test_decisions_go_into_the_change_history_with_an_optional_reason(client, world):
    [approved] = join(client, world, "newcomer", "OWNER", "A1").json()
    path = f"/api/join-requests/{approved['id']}/approve"
    body = {"reason": "Нотариален акт, показан на място"}
    assert client.post(path, json=body, headers=as_(world, "manager_a")).status_code == 204

    overview = client.get("/api/my-buildings", headers=as_(world, "manager_a")).json()
    building_id = overview["buildings"][0]["id"]
    history = f"/api/buildings/{building_id}/history"
    [change] = client.get(history, headers=as_(world, "manager_a")).json()["changes"]
    assert change["action"] == "OWNER_CONFIRMED"
    assert change["subject"] == "Ап. 1 · Вход А · Нов човек"
    assert change["reason"] == "Нотариален акт, показан на място"
    assert change["author"]

    # Only managers read it.
    assert client.get(history, headers=as_(world, "owner")).status_code == 403
