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


def test_a_company_owns_a_unit_and_its_representative_acts_for_it(client, b):  # noqa: F811
    body = {"name": "Липа Имоти ЕООД", "eik": "204 567 890", "email": "office@lipa.example"}
    # Only the manager writes owners into the house book.
    assert client.post(_url(b, "companies"), json=body, headers=b["georgi"]).status_code == 403
    assert (
        client.post(_url(b, "companies"), json={**body, "eik": "12345"}, headers=b["maria"]).status_code
        == 400
    )
    unknown = {**body, "representativeEmail": "nobody@example.com"}
    assert client.post(_url(b, "companies"), json=unknown, headers=b["maria"]).status_code == 400

    d = client.post(
        _url(b, "companies"),
        json={**body, "representativeEmail": "petar.units@example.com"},
        headers=b["maria"],
    ).json()
    company = next(p for p in d["people"] if p["kind"] == "COMPANY")
    assert (company["eik"], company["representative"]) == ("204567890", "Петър Николов")
    assert d["countedPeople"] == 3  # a company does not live anywhere
    # Петър now sees the unit as its owner, for the company.
    assert client.get(_url(b), headers=b["petar"]).status_code == 200
    mine = client.get(f"/api/buildings/{b['building']}/my-units", headers=b["petar"]).json()["units"]
    assert {u["number"] for u in mine} == {"2", "4"}

    url = _url(b, f"companies/{company['id']}/representative")
    assert client.put(url, json={"email": None}, headers=b["maria"]).status_code == 200
    assert client.get(_url(b), headers=b["petar"]).status_code == 404


def _charges(db, b, rule_id):  # noqa: F811
    import uuid

    from sqlalchemy import select

    from app.buildings.models import Unit
    from app.finance.models import Charge

    db.expire_all()
    rows = db.execute(
        select(Charge.unit_id, Charge.amount_cents).where(Charge.fee_rule_id == uuid.UUID(rule_id))
    )
    by_unit = {str(u): c for u, c in rows}
    a5 = next(u for u in db.get(Unit, uuid.UUID(b["a2"])).entrance.units if u.number == "5")
    return by_unit, by_unit.get(b["a2"], 0), by_unit.get(str(a5.id), 0)


def _rule_url(db, b):  # noqa: F811
    import uuid

    from app.buildings.models import Unit

    condominium_id = db.get(Unit, uuid.UUID(b["a2"])).entrance.condominium_id
    return f"/api/condominiums/{condominium_id}/fee-rules"


def test_a_fee_split_by_people_counts_animals_only_for_the_five_costs(client, db, b):  # noqa: F811
    from app.finance.charges import this_month

    client.post(_url(b, "animals"), json={"kind": "DOG"}, headers=b["georgi"])
    body = {
        "basis": "PER_PERSON",
        "amountCents": 90000,
        "dueDay": 10,
        "starts": this_month().isoformat(),
        "decision": "ОС 12.03.2026",
    }
    # ап. 2: three people (and a dog); ап. 5: nobody, so it pays as one person.
    light = client.post(
        _rule_url(db, b),
        json={**body, "category": "ELECTRICITY", "decision": "ОС 12.03.2026"},
        headers=b["maria"],
    ).json()
    assert light["countsAnimals"] is True and light["decision"] == "ОС 12.03.2026"
    by_unit, a2, a5 = _charges(db, b, light["id"])
    assert sum(by_unit.values()) == 90000 and abs(a2 - 4 * a5) <= 3
    management = client.post(
        _rule_url(db, b), json={**body, "category": "MANAGEMENT"}, headers=b["maria"]
    ).json()
    assert management["countsAnimals"] is False
    by_unit, a2, a5 = _charges(db, b, management["id"])
    assert sum(by_unit.values()) == 90000 and abs(a2 - 3 * a5) <= 3


def test_a_custom_plan_sets_each_units_amount(client, db, b):  # noqa: F811
    from app.finance.charges import this_month

    body = {
        "category": "EXTRA",
        "basis": "CUSTOM",
        "amountCents": 1,
        "dueDay": 10,
        "starts": this_month().isoformat(),
        "decision": "ОС 12.03.2026",
        "unitAmounts": [{"unitId": b["a2"], "amountCents": 2500}, {"unitId": b["a4"], "amountCents": 1000}],
    }
    rule = client.post(_rule_url(db, b), json=body, headers=b["maria"]).json()
    assert rule["amountCents"] == 3500 and rule["unitAmounts"][b["a2"]] == 2500
    by_unit, a2, _ = _charges(db, b, rule["id"])
    assert by_unit == {b["a2"]: 2500, b["a4"]: 1000}
    empty = {**body, "category": "MAINTENANCE", "unitAmounts": []}
    assert client.post(_rule_url(db, b), json=empty, headers=b["maria"]).status_code == 400


def test_the_house_book_pdf_is_for_the_manager_and_holds_the_book(client, db, b):  # noqa: F811
    import uuid

    from app.buildings.house_book import _unit_row
    from app.buildings.models import Unit

    client.post(
        _url(b, "household"), json={"fullName": "Баба Петрова", "birthMonth": "1950-01"}, headers=b["maria"]
    )
    away = {"personId": None, "fromMonth": "2026-07", "toMonth": "2026-08"}
    d = client.get(_url(b), headers=b["maria"]).json()
    away["personId"] = next(p["id"] for p in d["people"] if p["name"] == "Баба Петрова")
    client.post(_url(b, "absences"), json=away, headers=b["maria"])
    url = f"/api/buildings/{b['building']}/house-book.pdf"
    assert client.get(url, headers=b["georgi"]).status_code == 403
    pdf = client.get(url, headers=b["maria"])
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert "domova-kniga-" in pdf.headers["content-disposition"]

    db.expire_all()
    row = _unit_row(db, db.get(Unit, uuid.UUID(b["a2"])))
    assert "Георги Петров" in row[3] and "Ана Петрова" in row[3]
    assert row[4] == "Баба Петрова"  # Ана also owns it, so she is listed once, as an owner
    assert row[5] == "Баба Петрова: 07.2026 – 08.2026"
    assert row[6].startswith("Елена Стоянова (") and "досега" in row[6]
    assert "1950" not in " ".join(row)  # months of birth are not printed
