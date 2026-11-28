"""Unit data from the book of the condominium (ЗУЕС чл. 7, ал. 2, т. 1-2) and fees by ideal parts."""

import uuid

from app.buildings.models import Unit
from app.finance.charges import amounts_for, this_month
from app.finance.models import FeeBasis, FeeRule
from tests.test_units import b  # noqa: F401


def test_the_manager_enters_purpose_area_and_ideal_parts(client, db, b):  # noqa: F811
    url = f"/api/units/{b['a2']}/book"
    body = {"purpose": "APARTMENT", "areaM2": 78.4, "idealParts": 3.8, "reason": "От домовата книга"}
    unit = client.put(url, json=body, headers=b["maria"]).json()
    assert (unit["purpose"], unit["areaM2"], unit["idealParts"]) == ("APARTMENT", 78.4, 3.8)
    # The owner sees it on his apartment and in „Моите обекти“; he cannot change it.
    assert client.get(f"/api/units/{b['a2']}", headers=b["georgi"]).json()["idealParts"] == 3.8
    mine = client.get(f"/api/buildings/{b['building']}/my-units", headers=b["georgi"]).json()["units"]
    assert mine[0]["areaM2"] == 78.4
    assert client.put(url, json=body, headers=b["georgi"]).status_code == 403
    assert client.put(url, json=body, headers=b["stranger"]).status_code == 404
    # The register adds up the ideal parts, so the manager sees when they are not 100 %.
    register = client.get(f"/api/buildings/{b['building']}/register", headers=b["maria"]).json()
    assert register["idealPartsTotals"] == {"Вход А": 3.8}
    history = client.get(f"/api/buildings/{b['building']}/history", headers=b["maria"]).json()["changes"]
    assert history[0]["action"] == "UNIT_BOOK_CHANGED" and history[0]["reason"] == "От домовата книга"


def test_impossible_values_are_refused(client, b):  # noqa: F811
    url = f"/api/units/{b['a2']}/book"
    assert client.put(url, json={"idealParts": 120}, headers=b["maria"]).status_code == 400
    assert client.put(url, json={"areaM2": -3}, headers=b["maria"]).status_code == 400
    assert client.put(url, json={"purpose": "CASTLE"}, headers=b["maria"]).status_code == 400


def test_split_by_ideal_parts_never_loses_a_cent():
    rule = FeeRule(basis=FeeBasis.BY_IDEAL_PARTS, amount_cents=10000)
    assert amounts_for(rule, 3, [50.0, 30.0, 20.0]) == [5000, 3000, 2000]
    split = amounts_for(rule, 3, [33.333, 33.333, 33.334])
    assert sum(split) == 10000 and max(split) - min(split) <= 1
    assert amounts_for(rule, 2, [None, None]) == [0, 0]


def test_a_rule_by_ideal_parts_needs_them_for_every_unit(client, db, b):  # noqa: F811
    condominium_id = db.get(Unit, uuid.UUID(b["a2"])).entrance.condominium_id
    body = {
        "category": "REPAIR_FUND",
        "basis": "BY_IDEAL_PARTS",
        "amountCents": 60000,
        "dueDay": 10,
        "starts": this_month().isoformat(),
        "decision": "ОС 12.03.2026",
    }
    url = f"/api/condominiums/{condominium_id}/fee-rules"
    refused = client.post(url, json=body, headers=b["maria"])
    assert refused.status_code == 400 and "идеалните части" in refused.text
    # Once every unit has its share, the total is split by them.
    for unit in db.get(Unit, uuid.UUID(b["a2"])).entrance.units:
        unit.ideal_parts = 100 / 6
    db.commit()
    assert client.post(url, json=body, headers=b["maria"]).status_code == 201
