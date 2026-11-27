"""Registers of the manager (people, devices) and the support contacts of the building."""

import uuid

from app.access.models import AccessDevice
from app.buildings.models import Unit
from tests.test_units import b  # noqa: F401  (the same building, people and rights)


def test_the_manager_sees_everyone_in_the_units_they_manage(client, b):  # noqa: F811
    people = client.get(f"/api/buildings/{b['building']}/people", headers=b["maria"]).json()["people"]
    rows = {(p["name"], p["relation"], p["unit"], p["entrance"]) for p in people}
    assert ("Георги Петров", "OWNER", "2", "А") in rows
    assert ("Ана Петрова", "RESIDENT", "2", "А") in rows
    assert ("Елена Стоянова", "TENANT", "2", "А") in rows
    assert ("Петър Николов", "OWNER", "4", "А") in rows
    # Ана has no account: shown, but nothing to open a chat with.
    ana = next(p for p in people if p["name"] == "Ана Петрова")
    assert ana["userId"] is None
    # Owners come before the household for the same person and unit.
    ana_a2 = [p["relation"] for p in people if p["name"] == "Ана Петрова" and p["unit"] == "2"]
    assert ana_a2 == ["OWNER", "RESIDENT"]


def test_residents_and_strangers_do_not_get_the_people_list(client, b):  # noqa: F811
    url = f"/api/buildings/{b['building']}/people"
    assert client.get(url, headers=b["georgi"]).status_code == 403
    assert client.get(url, headers=b["stranger"]).status_code == 404


def test_devices_show_each_controller_and_who_may_open(client, db, b):  # noqa: F811
    entrance_id = db.get(Unit, uuid.UUID(b["a2"])).entrance_id
    db.add(AccessDevice(entrance_id=entrance_id, name="Главен вход А"))
    db.commit()
    body = client.get(f"/api/buildings/{b['building']}/devices", headers=b["maria"]).json()
    assert [(d["name"], d["entrance"], d["online"]) for d in body["devices"]] == [
        ("Главен вход А", "А", False)
    ]
    # Георги, Елена, Петър (with accounts) and Мария as manager; Ана has no account.
    assert body["devices"][0]["allowed"] == 4
    # Мария manages only А, so Б is not hers to list.
    assert body["entrancesWithoutDevice"] == []
    assert client.get(f"/api/buildings/{b['building']}/devices", headers=b["elena"]).status_code == 403


def test_the_manager_keeps_the_support_contacts_and_everyone_reads_them(client, b):  # noqa: F811
    url = f"/api/buildings/{b['building']}/support-contacts"
    lift = {
        "category": "LIFT",
        "name": "Асансьорна поддръжка",
        "note": "Дежурен 24/7",
        "phone": "0888 123 456",
    }
    created = client.post(url, json=lift, headers=b["maria"])
    assert created.status_code == 201
    assert created.json()["phone"] == "0888123456"

    seen = client.get(url, headers=b["georgi"]).json()
    assert [c["name"] for c in seen["contacts"]] == ["Асансьорна поддръжка"]
    assert seen["canEdit"] is False
    assert client.get(url, headers=b["maria"]).json()["canEdit"] is True
    assert client.get(url, headers=b["stranger"]).status_code == 404

    contact_id = created.json()["id"]
    # A resident may neither add, change nor remove.
    assert client.post(url, json=lift, headers=b["georgi"]).status_code == 403
    assert (
        client.put(f"/api/support-contacts/{contact_id}", json=lift, headers=b["georgi"]).status_code == 403
    )
    assert client.delete(f"/api/support-contacts/{contact_id}", headers=b["stranger"]).status_code == 404

    changed = client.put(
        f"/api/support-contacts/{contact_id}", json={**lift, "phone": "112"}, headers=b["maria"]
    ).json()
    assert changed["phone"] == "112"
    assert client.delete(f"/api/support-contacts/{contact_id}", headers=b["maria"]).status_code == 204
    assert client.get(url, headers=b["maria"]).json()["contacts"] == []


def test_a_support_contact_needs_a_name_and_a_real_phone(client, b):  # noqa: F811
    url = f"/api/buildings/{b['building']}/support-contacts"
    assert client.post(url, json={"category": "LIFT", "name": ""}, headers=b["maria"]).status_code == 400
    bad = {"category": "DOORS", "name": "Домофон", "phone": "обади се"}
    assert client.post(url, json=bad, headers=b["maria"]).status_code == 400


def test_about_gives_the_manager_account_for_the_contact_card(client, b):  # noqa: F811
    about = client.get(f"/api/buildings/{b['building']}/about", headers=b["georgi"]).json()
    assert [m["name"] for m in about["managers"]] == ["Мария Иванова"]
    assert about["managers"][0]["userId"] is not None


def test_support_contact_changes_are_in_the_history(client, b):  # noqa: F811
    url = f"/api/buildings/{b['building']}/support-contacts"
    lift = {"category": "LIFT", "name": "Асансьори ООД"}
    created = client.post(url, json={**lift, "reason": "Нов договор"}, headers=b["maria"]).json()
    client.delete(f"/api/support-contacts/{created['id']}?reason=Изтекъл договор", headers=b["maria"])
    history = f"/api/buildings/{b['building']}/history"
    changes = client.get(history, headers=b["maria"]).json()["changes"]
    assert [(c["action"], c["subject"], c["reason"]) for c in changes] == [
        ("CONTACT_REMOVED", "Асансьори ООД", "Изтекъл договор"),
        ("CONTACT_ADDED", "Асансьори ООД", "Нов договор"),
    ]
    assert changes[0]["author"] == "Мария Иванова"
