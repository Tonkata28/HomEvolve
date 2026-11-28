"""The dossier of a unit (ЗУЕС чл. 7) and how many people it counts as (чл. 51)."""

from datetime import date

from app.buildings.dossier import under_six
from tests.test_units import b  # noqa: F401


def _url(b, rest=""):  # noqa: F811
    return f"/api/units/{b['a2']}/dossier" if not rest else f"/api/units/{b['a2']}/{rest}"


def test_people_of_the_unit_and_the_manager_see_it_others_do_not(client, b):  # noqa: F811
    d = client.get(_url(b), headers=b["georgi"]).json()
    # Георги and Ана own it, Елена rents it: three adults, nothing entered yet.
    assert sorted(p["relation"] for p in d["people"]) == ["OWNER", "OWNER", "TENANT"]
    assert d["countedPeople"] == 3 and d["usage"] == "LIVED_IN" and d["canEdit"] is True
    assert client.get(_url(b), headers=b["maria"]).json()["canEdit"] is True
    tenant = client.get(_url(b), headers=b["elena"]).json()
    assert tenant["canEdit"] is False
    assert client.post(_url(b, "animals"), json={"kind": "DOG"}, headers=b["elena"]).status_code == 403
    assert client.get(_url(b), headers=b["petar"]).status_code == 404
    assert client.get(_url(b), headers=b["stranger"]).status_code == 404


def test_a_child_under_six_is_not_counted_and_age_is_required(client, b):  # noqa: F811
    body = {"fullName": "Дете Петрово", "relation": "RESIDENT"}
    assert client.post(_url(b, "household"), json=body, headers=b["georgi"]).status_code == 400
    this_year = date.today().year
    child = client.post(
        _url(b, "household"), json={**body, "birthMonth": f"{this_year - 2}-03"}, headers=b["georgi"]
    ).json()
    assert child["countedPeople"] == 3  # 3 adults + a child who does not pay
    kid = next(p for p in child["people"] if p["name"] == "Дете Петрово")
    assert kid["underSix"] is True and kid["birthMonth"] == f"{this_year - 2}-03"
    grown = client.post(
        _url(b, "household"),
        json={**body, "fullName": "Баба Петрова", "birthMonth": "1950-01"},
        headers=b["maria"],
    ).json()
    assert grown["countedPeople"] == 4
    # The history says who entered it.
    changes = client.get(f"/api/buildings/{b['building']}/history", headers=b["maria"]).json()["changes"]
    assert changes[0]["action"] == "HOUSEHOLD_ADDED" and changes[1]["author"] == "Георги Петров"


def test_animals_count_only_where_the_rule_says_and_the_passport_is_optional(client, b):  # noqa: F811
    d = client.post(_url(b, "animals"), json={"kind": "DOG", "name": "Рекс"}, headers=b["georgi"]).json()
    assert d["animals"][0]["passport"] is None
    assert (d["countedPeople"], d["countedWithAnimals"]) == (3, 4)
    animal_id = d["animals"][0]["id"]
    d = client.delete(_url(b, f"animals/{animal_id}"), headers=b["georgi"]).json()
    assert d["animals"] == [] and d["countedWithAnimals"] == 3


def test_owner_who_rents_it_out_and_months_away(client, b):  # noqa: F811
    d = client.get(_url(b), headers=b["maria"]).json()
    georgi = next(p for p in d["people"] if p["name"] == "Георги Петров")
    d = client.put(_url(b, f"people/{georgi['id']}"), json={"livesHere": False}, headers=b["maria"]).json()
    assert d["countedPeople"] == 2
    month = date.today().replace(day=1).strftime("%Y-%m")
    elena = next(p for p in d["people"] if p["relation"] == "TENANT")
    away = {"personId": elena["id"], "fromMonth": month, "toMonth": month}
    d = client.post(_url(b, "absences"), json=away, headers=b["maria"]).json()
    assert d["countedPeople"] == 1 and d["absences"][0]["person"] == "Елена Стоянова"
    backwards = {**away, "fromMonth": "2030-05", "toMonth": "2030-01"}
    assert client.post(_url(b, "absences"), json=backwards, headers=b["maria"]).status_code == 400


def test_empty_short_stay_and_business_use(client, b):  # noqa: F811
    d = client.put(_url(b, "usage"), json={"usage": "EMPTY"}, headers=b["maria"]).json()
    assert d["countedPeople"] == 1
    d = client.put(_url(b, "usage"), json={"usage": "BUSINESS"}, headers=b["maria"]).json()
    assert d["usageMultiplier"] == 3 and d["countedPeople"] == 9
    d = client.put(
        _url(b, "usage"),
        json={"usage": "BUSINESS", "usageMultiplier": 5, "agreements": "Наемателят плаща асансьора"},
        headers=b["maria"],
    ).json()
    assert d["countedPeople"] == 15 and d["agreements"] == "Наемателят плаща асансьора"
    too_much = {"usage": "BUSINESS", "usageMultiplier": 7}
    assert client.put(_url(b, "usage"), json=too_much, headers=b["maria"]).status_code == 400


def test_under_six_turns_off_in_the_month_of_the_sixth_birthday():
    born = date(2020, 5, 1)
    assert under_six(born, date(2026, 4, 1)) is True
    assert under_six(born, date(2026, 5, 1)) is False
    assert under_six(None, date(2026, 5, 1)) is False
