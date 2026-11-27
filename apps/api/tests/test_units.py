"""The "Сграда" section: my units, one unit with its people, the building, and the register."""

import pytest

from app.auth import sessions
from app.buildings.models import ManagementMode, Occupancy, OccupancyKind, Ownership, Person
from app.buildings.setup import find_unit
from app.seed import create_building, demo_user, make_manager, make_owner, make_tenant, three_per_floor


def bearer(db, user):
    return {"Authorization": "Bearer " + sessions.create_session(db, user, None).access_token}


@pytest.fixture
def b(db):
    """Entrances А and Б. Мария manages А. Георги owns ап. 2 in А together with Ана, who never
    registered; Елена rents ап. 2; Петър owns ап. 4 in А; ап. 5 has no owner in the house book."""
    condos = create_building(
        db,
        name="Обекти",
        address="ул. Обекти 3",
        city="Варна",
        mode=ManagementMode.SEPARATE,
        entrances={"А": three_per_floor(6), "Б": three_per_floor(3)},
        codes={"А": "UNITSTSA", "Б": "UNITSTSB"},
    )
    people = {
        "maria": demo_user(db, "maria.units@example.com", "Мария Иванова"),
        "georgi": demo_user(db, "georgi.units@example.com", "Георги Петров"),
        "elena": demo_user(db, "elena.units@example.com", "Елена Стоянова"),
        "petar": demo_user(db, "petar.units@example.com", "Петър Николов"),
        "stranger": demo_user(db, "stranger.units@example.com", "Външен Човек"),
    }
    a2 = find_unit(db, condos["А"], "А", "2")
    make_manager(db, people["maria"], condos["А"])
    make_owner(db, people["georgi"], a2)
    ana = Person(full_name="Ана Петрова")
    db.add(ana)
    db.flush()
    db.add(Ownership(unit_id=a2.id, person_id=ana.id))
    db.add(Occupancy(unit_id=a2.id, person_id=ana.id, kind=OccupancyKind.RESIDENT))
    make_tenant(db, people["elena"], a2)
    make_owner(db, people["petar"], find_unit(db, condos["А"], "А", "4"))
    for unit in find_unit(db, condos["А"], "А", "5").entrance.units:
        if unit.number not in ("2", "4", "5"):
            db.add(Ownership(unit_id=unit.id, person_id=ana.id))
    db.commit()
    data = {name: bearer(db, user) for name, user in people.items()}
    data |= {"building": str(condos["А"].building_id), "a2": str(a2.id)}
    data["a4"] = str(find_unit(db, condos["А"], "А", "4").id)
    return data


def test_my_units_list_what_i_own_or_rent(client, b):
    georgi = client.get(f"/api/buildings/{b['building']}/my-units", headers=b["georgi"]).json()
    assert [(u["number"], u["entrance"], u["floor"], u["relation"]) for u in georgi["units"]] == [
        ("2", "А", 1, "OWNER")
    ]
    assert georgi["unitCount"] == 9
    elena = client.get(f"/api/buildings/{b['building']}/my-units", headers=b["elena"]).json()
    assert [u["relation"] for u in elena["units"]] == ["TENANT"]
    assert client.get(f"/api/buildings/{b['building']}/my-units", headers=b["stranger"]).status_code == 404


def test_the_people_of_a_unit_see_each_other_and_nobody_else_does(client, b):
    unit = client.get(f"/api/units/{b['a2']}", headers=b["georgi"]).json()
    assert [(p["name"], p["me"], p["hasAccount"]) for p in unit["owners"]] == [
        ("Георги Петров", True, True),
        ("Ана Петрова", False, False),
    ]
    assert [p["name"] for p in unit["household"]] == ["Ана Петрова"]
    assert [p["name"] for p in unit["tenants"]] == ["Елена Стоянова"]
    assert unit["isOwner"] is True and unit["joinCode"] == "UNITSTSA"

    # The tenant sees the people too, but gets no code to invite others.
    tenant = client.get(f"/api/units/{b['a2']}", headers=b["elena"]).json()
    assert tenant["isOwner"] is False and tenant["joinCode"] is None
    # The manager of the entrance sees it; a neighbour and a stranger do not.
    manager = client.get(f"/api/units/{b['a2']}", headers=b["maria"])
    assert manager.status_code == 200
    # The manager may invite the owner from the house book (Ана has no profile yet).
    assert manager.json()["canManage"] is True and manager.json()["joinCode"] == "UNITSTSA"
    assert unit["canManage"] is False and tenant["canManage"] is False
    assert client.get(f"/api/units/{b['a2']}", headers=b["petar"]).status_code == 404
    assert client.get(f"/api/units/{b['a2']}", headers=b["stranger"]).status_code == 404


def test_everybody_in_the_building_sees_its_structure_and_managers(client, b):
    about = client.get(f"/api/buildings/{b['building']}/about", headers=b["elena"]).json()
    assert (about["entranceCount"], about["floorCount"], about["unitCount"]) == (2, 2, 9)
    assert [(e["name"], e["units"], e["floors"]) for e in about["entrances"]] == [("А", 6, 2), ("Б", 3, 1)]
    assert [(m["name"], m["entrances"]) for m in about["managers"]] == [("Мария Иванова", ["А"])]
    assert client.get(f"/api/buildings/{b['building']}/about", headers=b["stranger"]).status_code == 404


def test_only_a_manager_sees_the_register_of_the_units_they_manage(client, b):
    register = client.get(f"/api/buildings/{b['building']}/register", headers=b["maria"]).json()
    rows = {u["number"]: u for u in register["units"]}
    assert set(rows) == {"1", "2", "3", "4", "5", "6"}  # entrance Б is managed by somebody else
    assert rows["2"]["owners"] == ["Ана Петрова", "Георги Петров"] and rows["2"]["confirmedOwners"] == 1
    assert rows["5"]["needsCheck"] is True and rows["4"]["needsCheck"] is False
    assert client.get(f"/api/buildings/{b['building']}/register", headers=b["georgi"]).status_code == 403
