"""„Добави обект“: someone already in the building asks for one more unit without the code."""

from app.buildings.models import JoinRequest, RequestStatus
from tests.test_buildings import as_, world  # noqa: F401  (pytest fixture)


def add(client, world, who, role, *unit_keys):  # noqa: F811
    return client.post(
        f"/api/buildings/{building_id(client, world)}/add-units",
        headers=as_(world, who),
        json={"role": role, "unitIds": [str(world["units"][k]) for k in unit_keys]},
    )


def building_id(client, world):  # noqa: F811
    [building] = client.get("/api/my-buildings", headers=as_(world, "owner")).json()["buildings"]
    return building["id"]


def test_the_list_offers_every_entrance_without_my_own_units(client, world):  # noqa: F811
    response = client.get(
        f"/api/buildings/{building_id(client, world)}/add-units", headers=as_(world, "owner")
    )
    assert response.status_code == 200
    body = response.json()
    assert [e["name"] for e in body["entrances"]] == ["А", "Б"]
    # The owner already has А 4, so it is not offered again.
    assert [u["number"] for u in body["entrances"][0]["units"]] == ["1", "2", "3", "5", "6"]
    assert "Собственик" not in response.text  # still no names of people


def test_someone_outside_the_building_gets_not_found(client, world):  # noqa: F811
    bid = building_id(client, world)
    assert client.get(f"/api/buildings/{bid}/add-units", headers=as_(world, "stranger")).status_code == 404
    response = client.post(
        f"/api/buildings/{bid}/add-units",
        headers=as_(world, "stranger"),
        json={"role": "OWNER", "unitIds": [str(world["units"]["A1"])]},
    )
    assert response.status_code == 404


def test_the_request_waits_for_the_manager_of_that_unit(client, world, db):  # noqa: F811
    # B1 is in entrance Б, which has its own manager: the request goes to that condominium.
    response = add(client, world, "owner", "OWNER", "B1")
    assert response.status_code == 201
    [request] = db.query(JoinRequest).all()
    assert request.status == RequestStatus.PENDING

    incoming_b = client.get("/api/join-requests/incoming", headers=as_(world, "manager_b")).json()
    incoming_a = client.get("/api/join-requests/incoming", headers=as_(world, "manager_a")).json()
    assert [r["unit"] for r in incoming_b] == ["1"]
    assert incoming_a == []


def test_my_own_unit_cannot_be_asked_for_again(client, world):  # noqa: F811
    response = add(client, world, "owner", "OWNER", "A4")
    assert response.status_code == 409
    assert response.json()["code"] == "ALREADY_JOINED"


def test_a_tenant_still_asks_for_one_unit(client, world):  # noqa: F811
    response = add(client, world, "owner", "TENANT", "A1", "B1")
    assert response.status_code == 400
