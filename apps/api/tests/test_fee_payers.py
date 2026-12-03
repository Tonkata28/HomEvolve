"""„Кой какво плаща“: the owner and the tenant of a rented unit share its fees under their lease."""

import pytest

from app.auth import sessions
from app.buildings.models import ManagementMode
from app.buildings.setup import find_unit
from app.finance.payments import _fake
from app.seed import create_building, demo_user, make_manager, make_owner, make_tenant, three_per_floor
from tests.test_finance import add_rule


def bearer(db, user):
    return {"Authorization": "Bearer " + sessions.create_session(db, user, None).access_token}


@pytest.fixture
def rented(client, db):
    """Ап. 2 is owned by Георги and rented by Елена; ап. 3 has only a tenant, Иван.

    Every unit pays 5 € cleaning (the tenant's by default) and 15 € repair fund (the owner's).
    """
    condos = create_building(
        db,
        name="Под наем",
        address="ул. Тест 2",
        city="София",
        mode=ManagementMode.TOGETHER,
        entrances={"А": three_per_floor(6)},
        codes={"*": "RENTTEST"},
    )
    condo = condos["А"]
    users = {
        "manager": demo_user(db, "m.rent@example.com", "Мария"),
        "owner": demo_user(db, "o.rent@example.com", "Георги"),
        "tenant": demo_user(db, "t.rent@example.com", "Елена"),
        "lone_tenant": demo_user(db, "l.rent@example.com", "Иван"),
        "stranger": demo_user(db, "s.rent@example.com", "Друг"),
    }
    make_manager(db, users["manager"], condo)
    make_owner(db, users["owner"], find_unit(db, condo, "А", "2"))
    make_tenant(db, users["tenant"], find_unit(db, condo, "А", "2"))
    make_tenant(db, users["lone_tenant"], find_unit(db, condo, "А", "3"))
    db.commit()
    _fake.result = "paid"
    world = {key: bearer(db, user) for key, user in users.items()}
    world |= {
        "condo": condo,
        "building_id": str(condo.building_id),
        "unit": str(find_unit(db, condo, "А", "2").id),
        "lone_unit": str(find_unit(db, condo, "А", "3").id),
    }
    assert add_rule(client, world, "CLEANING", 500).status_code == 201
    assert add_rule(client, world, "REPAIR_FUND", 1500).status_code == 201
    return world


def my_unit(client, world, who):
    [unit] = client.get(f"/api/buildings/{world['building_id']}/finance/me", headers=world[who]).json()[
        "units"
    ]
    return unit


def payers_of(unit):
    return {i["category"]: i["payer"] for m in unit["months"] for i in m["items"]}


def set_payers(client, world, who, **payers):
    body = {"payers": [{"category": c, "payer": p} for c, p in payers.items()]}
    return client.put(f"/api/units/{world['unit']}/fee-payers", headers=world[who], json=body)


def test_by_default_the_repair_fund_is_the_owners_and_the_rest_the_tenants(client, rented):
    owner = my_unit(client, rented, "owner")
    tenant = my_unit(client, rented, "tenant")
    assert payers_of(owner) == {"CLEANING": "TENANT", "REPAIR_FUND": "OWNER"}
    # Both see the whole unit: the same charges and the same total.
    assert owner["dueCents"] == tenant["dueCents"] == 2000
    assert (owner["mySide"], owner["myDueCents"]) == ("OWNER", 1500)
    assert (tenant["mySide"], tenant["myDueCents"]) == ("TENANT", 500)


def test_the_owner_moves_a_category_to_the_tenant(client, rented):
    response = set_payers(client, rented, "owner", REPAIR_FUND="TENANT")
    assert response.status_code == 200
    assert response.json()["canEdit"] is True
    assert my_unit(client, rented, "tenant")["myDueCents"] == 2000
    assert my_unit(client, rented, "owner")["myDueCents"] == 0

    # Back to the default: the stored change is dropped and the split is as before.
    assert set_payers(client, rented, "owner", REPAIR_FUND="OWNER").status_code == 200
    assert my_unit(client, rented, "owner")["myDueCents"] == 1500


def test_the_tenant_sees_the_split_but_cannot_change_it(client, rented):
    read = client.get(f"/api/units/{rented['unit']}/fee-payers", headers=rented["tenant"]).json()
    assert read["applies"] is True and read["canEdit"] is False
    assert set_payers(client, rented, "tenant", REPAIR_FUND="TENANT").status_code == 403


def test_someone_else_does_not_see_the_unit(client, rented):
    assert (
        client.get(f"/api/units/{rented['unit']}/fee-payers", headers=rented["stranger"]).status_code == 404
    )
    assert set_payers(client, rented, "stranger", CLEANING="OWNER").status_code == 404


def test_without_an_owner_in_the_app_the_tenant_pays_everything(client, rented):
    unit = my_unit(client, rented, "lone_tenant")
    assert set(payers_of(unit).values()) == {None}
    assert unit["mySide"] is None
    assert unit["myDueCents"] == unit["dueCents"] == 2000
    read = client.get(f"/api/units/{rented['lone_unit']}/fee-payers", headers=rented["lone_tenant"]).json()
    assert read == {"applies": False, "canEdit": False, "payers": []}
