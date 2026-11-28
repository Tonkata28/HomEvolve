"""Fees, monthly charges, payments and reports against the real PostgreSQL test database.

Payments go through the stand-in gateway (no Stripe keys in tests), which behaves like a page
that was paid at once. The acceptance tests AT02–AT05 of the specification are marked below.
"""

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app.auth import sessions
from app.buildings.models import CondominiumStatus, ManagementMode
from app.buildings.setup import find_unit
from app.finance.charges import amounts_for, generate_month, next_month, this_month
from app.finance.models import Charge, FeeBasis, FeeRule, JournalEntry, JournalKind, Payment
from app.finance.payments import _fake
from app.seed import create_building, demo_user, make_manager, make_owner, make_tenant, three_per_floor


def bearer(db, user):
    return {"Authorization": "Bearer " + sessions.create_session(db, user, None).access_token}


@pytest.fixture
def building(db):
    """A building of 6 apartments: Мария manages it, Георги owns ап. 2, Елена rents ап. 3."""
    condos = create_building(
        db,
        name="Тестова",
        address="ул. Тест 1",
        city="София",
        mode=ManagementMode.TOGETHER,
        entrances={"А": three_per_floor(6)},
        codes={"*": "FINTEST1"},
    )
    condo = condos["А"]
    maria = demo_user(db, "maria.fin@example.com", "Мария")
    georgi = demo_user(db, "georgi.fin@example.com", "Георги")
    elena = demo_user(db, "elena.fin@example.com", "Елена")
    stranger = demo_user(db, "stranger.fin@example.com", "Друг")
    make_manager(db, maria, condo)
    make_owner(db, georgi, find_unit(db, condo, "А", "2"))
    make_tenant(db, elena, find_unit(db, condo, "А", "3"))
    db.commit()
    _fake.result = "paid"
    return {
        "condo": condo,
        "building_id": str(condo.building_id),
        "manager": bearer(db, maria),
        "owner": bearer(db, georgi),
        "tenant": bearer(db, elena),
        "stranger": bearer(db, stranger),
        "unit": str(find_unit(db, condo, "А", "2").id),
    }


def add_rule(client, b, category="CLEANING", cents=500, basis="PER_UNIT", starts=None):
    starts = (starts or this_month()).isoformat()
    body = {
        "category": category,
        "basis": basis,
        "amountCents": cents,
        "dueDay": 10,
        "starts": starts,
        "decision": "ОС 12.03.2026",
    }
    return client.post(f"/api/condominiums/{b['condo'].id}/fee-rules", headers=b["manager"], json=body)


def my_finance(client, b, who="owner"):
    return client.get(f"/api/buildings/{b['building_id']}/finance/me", headers=b[who])


def test_split_equally_never_loses_a_cent():
    rule = FeeRule(basis=FeeBasis.SPLIT_EQUALLY, amount_cents=10000)
    assert amounts_for(rule, 3) == [3334, 3333, 3333]
    assert sum(amounts_for(rule, 7)) == 10000
    assert amounts_for(FeeRule(basis=FeeBasis.PER_UNIT, amount_cents=500), 2) == [500, 500]


def test_rule_for_this_month_is_charged_once(client, db, building):
    """AT03: generating the month again creates nothing new."""
    assert add_rule(client, building).status_code == 201
    assert add_rule(client, building, "ELEVATOR", 2400, "SPLIT_EQUALLY").status_code == 201
    count = select(func.count()).select_from(Charge)
    assert db.scalar(count) == 12
    assert generate_month(db, building["condo"].id, this_month()) == 0
    db.commit()
    generate = f"/api/condominiums/{building['condo'].id}/charges/generate"
    again = client.post(generate, headers=building["manager"], json={"month": this_month().isoformat()})
    assert again.json() == {"created": 0}
    assert db.scalar(count) == 12
    assert db.scalar(select(func.count()).select_from(JournalEntry)) == 12

    unit = my_finance(client, building).json()["units"][0]
    month = unit["months"][0]
    assert month["dueCents"] == 500 + 400  # 24,00 € elevator split between 6 apartments
    assert not month["overdue"]  # charged today: never late on the first day
    # The chart: six months, oldest first; only this month has charges so far.
    history = unit["history"]
    assert len(history) == 6 and history[-1]["period"] == this_month().isoformat()
    assert [m["chargedCents"] for m in history] == [0, 0, 0, 0, 0, 900]


def test_only_the_manager_sets_fees_and_changes_wait_for_next_month(client, building):
    assert add_rule(client, building).status_code == 201
    rules = f"/api/condominiums/{building['condo'].id}/fee-rules"
    assert client.get(rules, headers=building["owner"]).status_code == 404
    body = {
        "category": "CLEANING",
        "basis": "PER_UNIT",
        "amountCents": 700,
        "starts": this_month().isoformat(),
        "decision": "ОС 12.03.2026",
    }
    assert client.post(rules, headers=building["owner"], json=body).status_code == 404
    # This month is already charged: the new price may start only next month.
    assert client.post(rules, headers=building["manager"], json=body).status_code == 400
    later = {**body, "starts": next_month(this_month()).isoformat()}
    assert client.post(rules, headers=building["manager"], json=later).status_code == 201
    listed = client.get(rules, headers=building["manager"]).json()
    assert [(r["amountCents"], r["ends"]) for r in listed] == [
        (500, next_month(this_month()).isoformat()),
        (700, None),
    ]
    assert (
        client.post(rules, headers=building["manager"], json={**later, "starts": "2026-12-15"}).status_code
        == 400
    )


def test_pay_all_confirms_once_and_records_the_journal(client, db, building):
    """AT05: the webhook and the app's check may both confirm; the money is counted once."""
    add_rule(client, building)
    add_rule(client, building, "REPAIR_FUND", 1500)
    mine = my_finance(client, building).json()
    assert mine["testPayments"] is True  # no live key: the pay screen names the test card
    unit = mine["units"][0]
    ids = [item["id"] for item in unit["months"][0]["items"]]
    created = client.post(
        "/api/payments",
        headers=building["owner"],
        json={"unitId": unit["unitId"], "chargeIds": ids, "returnOrigin": "https://evil.example"},
    )
    assert created.status_code == 201
    payment_id = created.json()["paymentId"]
    # An unknown return address is replaced by our own site.
    assert created.json()["checkoutUrl"] == f"http://localhost:5173/payments/{payment_id}"

    for _ in range(3):
        status = client.get(f"/api/payments/{payment_id}", headers=building["owner"]).json()
        assert status["status"] == "CONFIRMED" and status["amountCents"] == 2000
    entries = select(func.count()).select_from(JournalEntry).where(JournalEntry.kind == JournalKind.PAYMENT)
    assert db.scalar(entries) == 2
    after = my_finance(client, building).json()["units"][0]
    assert after["dueCents"] == 0 and [m["dueCents"] for m in after["months"]] == [0]
    assert after["lastPayment"]["amountCents"] == 2000
    # „Плащания и разписки“: the payment once, by card, for the month it covered.
    [row] = after["payments"]
    assert row["id"] == payment_id and row["amountCents"] == 2000 and row["method"] == "CARD"
    assert row["periods"] == [unit["months"][0]["period"]]
    history = client.get(
        f"/api/buildings/{building['building_id']}/finance/history", headers=building["manager"]
    ).json()
    assert history["accountCents"] == 2000  # the card payment is on the account, not in the cash
    assert after["collection"] == {"paidUnits": 1, "totalUnits": 6}
    # Paying the same charges again is refused.
    again = client.post(
        "/api/payments", headers=building["owner"], json={"unitId": unit["unitId"], "chargeIds": ids}
    )
    assert again.status_code == 409


def test_partial_payment_leaves_the_rest(client, building):
    """AT04: paying some items leaves exactly the others."""
    add_rule(client, building)
    add_rule(client, building, "ELEVATOR", 800)
    unit = my_finance(client, building).json()["units"][0]
    cleaning = next(i for i in unit["months"][0]["items"] if i["category"] == "CLEANING")
    pay = {"unitId": unit["unitId"], "chargeIds": [cleaning["id"]]}
    payment_id = client.post("/api/payments", headers=building["owner"], json=pay).json()["paymentId"]
    client.get(f"/api/payments/{payment_id}", headers=building["owner"])
    after = my_finance(client, building).json()["units"][0]
    assert after["dueCents"] == 800
    assert [i["dueCents"] for i in after["months"][0]["items"]] == [0, 800]


def test_failed_payment_changes_nothing(client, building):
    add_rule(client, building)
    unit = my_finance(client, building).json()["units"][0]
    ids = [i["id"] for i in unit["months"][0]["items"]]
    payment_id = client.post(
        "/api/payments", headers=building["owner"], json={"unitId": unit["unitId"], "chargeIds": ids}
    ).json()["paymentId"]
    _fake.result = "failed"
    assert client.get(f"/api/payments/{payment_id}", headers=building["owner"]).json()["status"] == "FAILED"
    assert my_finance(client, building).json()["units"][0]["dueCents"] == 500


def test_strangers_see_and_pay_nothing(client, building):
    """AT02: the server refuses another person's apartment."""
    add_rule(client, building)
    assert my_finance(client, building, "stranger").status_code == 404
    unit = my_finance(client, building).json()["units"][0]
    ids = [i["id"] for i in unit["months"][0]["items"]]
    body = {"unitId": unit["unitId"], "chargeIds": ids}
    assert client.post("/api/payments", headers=building["stranger"], json=body).status_code == 404
    # The tenant of another apartment cannot pay ап. 2 either, but sees and pays their own.
    assert client.post("/api/payments", headers=building["tenant"], json=body).status_code == 404
    assert my_finance(client, building, "tenant").json()["units"][0]["unitLabel"] == "Ап. 3 · Вход А"


def test_manager_overview_history_report_and_csv(client, db, building):
    add_rule(client, building)
    add_rule(client, building, "REPAIR_FUND", 1500)
    unit = my_finance(client, building).json()["units"][0]
    ids = [i["id"] for i in unit["months"][0]["items"]]
    pid = client.post(
        "/api/payments", headers=building["owner"], json={"unitId": unit["unitId"], "chargeIds": ids}
    ).json()["paymentId"]
    client.get(f"/api/payments/{pid}", headers=building["owner"])

    base = f"/api/buildings/{building['building_id']}/finance"
    condo = f"condominiumId={building['condo'].id}"
    manage = client.get(f"{base}/manage", headers=building["manager"]).json()
    assert manage["chargedCents"] == 6 * 2000 and manage["collectedCents"] == 2000
    assert manage["paidUnits"] == 1 and manage["totalUnits"] == 6
    assert manage["condominiums"] == [{"id": str(building["condo"].id), "label": "Цялата сграда"}]
    assert client.get(f"{base}/manage", headers=building["owner"]).status_code == 404

    hist = client.get(f"{base}/history?{condo}", headers=building["manager"]).json()
    assert {f["fund"]: f["balanceCents"] for f in hist["funds"]} == {"REPAIR": 1500, "MAINTENANCE": 500}

    # Every member sees the totals (transparency); only the manager gets the per-apartment CSV.
    assert client.get(f"{base}/report?{condo}", headers=building["owner"]).json()["collectedCents"] == 2000
    assert client.get(f"{base}/report?{condo}", headers=building["stranger"]).status_code == 404
    month = this_month().isoformat()
    csv = client.get(f"{base}/report.csv?{condo}&month={month}", headers=building["manager"])
    assert csv.status_code == 200 and "Ап. 2 · Вход А;Почистване;5,00;5,00;0,00" in csv.text
    assert (
        client.get(f"{base}/report.csv?{condo}&month={month}", headers=building["owner"]).status_code == 404
    )


def test_overdue_units_are_listed(client, db, building):
    add_rule(client, building)
    charge = db.scalars(select(Charge)).first()
    db.execute(text("UPDATE charges SET due_date = due_date - 40"))
    db.commit()
    unpaid = client.get(
        f"/api/buildings/{building['building_id']}/finance/manage", headers=building["manager"]
    ).json()
    assert len(unpaid["unpaid"]) == 6 and unpaid["unpaid"][0]["dueCents"] == charge.amount_cents
    owner = my_finance(client, building).json()["units"][0]
    assert owner["overdueMonths"] == 1 and owner["months"][0]["overdue"]


def test_journal_cannot_be_changed_or_deleted(client, db, building):
    """AT17-style guarantee from the database itself: the journal only grows."""
    add_rule(client, building)
    with pytest.raises(DBAPIError):
        db.execute(text("UPDATE journal_entries SET amount_cents = 1"))
    db.rollback()
    with pytest.raises(DBAPIError):
        db.execute(text("DELETE FROM journal_entries"))
    db.rollback()


def test_disputed_condominium_is_frozen(client, db, building):
    building["condo"].status = CondominiumStatus.DISPUTED
    db.commit()
    assert add_rule(client, building).status_code == 409
    assert db.scalar(select(func.count()).select_from(Payment)) == 0


def test_a_fee_rule_needs_the_general_meetings_decision(client, building):
    """ЗУЕС чл. 11, ал. 1, т. 5 и чл. 17, ал. 2, т. 8: the manager only enters what the meeting decided."""
    body = {
        "category": "CLEANING",
        "basis": "PER_UNIT",
        "amountCents": 500,
        "starts": this_month().isoformat(),
    }
    url = f"/api/condominiums/{building['condo'].id}/fee-rules"
    assert client.post(url, headers=building["manager"], json=body).status_code == 400
    assert client.post(url, headers=building["manager"], json={**body, "decision": "  "}).status_code == 400
    saved = client.post(
        url, headers=building["manager"], json={**body, "decision": "Протокол от 12.03.2026, т. 3"}
    )
    assert saved.status_code == 201 and saved.json()["decision"] == "Протокол от 12.03.2026, т. 3"


def test_one_general_rule_changes_the_chosen_categories_and_keeps_the_sums(client, building):
    """„Общо правило“ (ЗУЕС чл. 51, ал. 9): preview first, then one change for many categories."""
    add_rule(client, building, "CLEANING", 500)
    add_rule(client, building, "ELEVATOR", 800)
    add_rule(client, building, "REPAIR_FUND", 300, basis="SPLIT_EQUALLY")
    url = f"/api/condominiums/{building['condo'].id}/fee-rules/basis"
    body = {"basis": "SPLIT_EQUALLY", "categories": ["CLEANING", "ELEVATOR"], "decision": "ОС 12.03.2026"}

    preview = client.post(url, headers=building["manager"], json=body).json()
    assert preview["applied"] is False
    cleaning = preview["changes"][0]
    units = len(cleaning["units"])
    # 5 € per apartment becomes the same money as a total, so each apartment still pays 5 €.
    assert cleaning["newAmountCents"] == 500 * units
    assert {u["amountCents"] for u in cleaning["units"]} == {500}
    rules = client.get(
        f"/api/condominiums/{building['condo'].id}/fee-rules", headers=building["manager"]
    ).json()
    assert {r["basis"] for r in rules if r["category"] == "CLEANING"} == {"PER_UNIT"}  # nothing changed yet

    done = client.post(url, headers=building["manager"], json={**body, "apply": True}).json()
    assert done["applied"] is True
    rules = client.get(
        f"/api/condominiums/{building['condo'].id}/fee-rules", headers=building["manager"]
    ).json()
    newest = {r["category"]: r for r in sorted(rules, key=lambda r: r["starts"])}
    assert (
        newest["CLEANING"]["basis"] == "SPLIT_EQUALLY" and newest["CLEANING"]["decision"] == "ОС 12.03.2026"
    )
    assert newest["ELEVATOR"]["amountCents"] == 800 * units

    fund = {**body, "categories": ["REPAIR_FUND"]}
    refused = client.post(url, headers=building["manager"], json=fund)
    assert refused.status_code == 400 and "идеални части" in refused.text
    no_decision = {k: v for k, v in body.items() if k != "decision"}
    assert client.post(url, headers=building["manager"], json=no_decision).status_code == 400
    assert client.post(url, headers=building["owner"], json=body).status_code == 404


def test_manager_reminds_a_late_unit_once_a_day(client, db, building):
    """„Напомни“: the unit's people get a notification; a second one the same day is refused."""
    from datetime import timedelta

    from app.db import utcnow

    add_rule(client, building)
    for charge in db.scalars(select(Charge)):
        charge.due_date = utcnow().date() - timedelta(days=3)
    db.commit()
    unit = building["unit"]

    # Only the manager, and only for a unit that owes something after its due date.
    assert client.post(f"/api/units/{unit}/remind", headers=building["owner"]).status_code == 404
    assert client.post(f"/api/units/{unit}/remind", headers=building["manager"]).status_code == 200
    bell = client.get("/api/notifications", headers=building["owner"]).json()
    reminder = next(n for n in bell["items"] if n["kind"] == "FEE_REMINDER")
    assert reminder["params"]["dueCents"] == 500 and reminder["params"]["managerName"] == "Мария"
    assert client.post(f"/api/units/{unit}/remind", headers=building["manager"]).status_code == 429

    unpaid = client.get(
        f"/api/buildings/{building['building_id']}/finance/manage", headers=building["manager"]
    ).json()["unpaid"]
    assert next(u for u in unpaid if u["unitId"] == unit)["lastRemindedAt"] is not None
