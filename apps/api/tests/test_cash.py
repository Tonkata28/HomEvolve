"""The cash book against the real PostgreSQL test database: acceptance tests AT14–AT17."""

import base64

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.auth import sessions
from app.buildings.models import ManagementMode, Person
from app.buildings.setup import find_unit
from app.finance.charges import next_month, this_month
from app.seed import create_building, demo_user, make_manager, make_owner, make_tenant, three_per_floor

PDF = base64.b64encode(b"%PDF-1.4 invoice 4182").decode()
PDF_OTHER = base64.b64encode(b"%PDF-1.4 invoice 9999").decode()


def bearer(db, user):
    return {"Authorization": "Bearer " + sessions.create_session(db, user, None).access_token}


@pytest.fixture
def b(client, db):
    """Мария manages; Георги owns ап. 2; Петър owns ап. 4 and will be the controller; Елена rents ап. 3.
    Ап. 5 belongs to someone from the house book without an account. Fees: 5 € cleaning, 8 € elevator."""
    condos = create_building(
        db,
        name="Каса",
        address="ул. Каса 1",
        city="София",
        mode=ManagementMode.TOGETHER,
        entrances={"А": three_per_floor(6)},
        codes={"*": "CASHTST1"},
    )
    condo = condos["А"]
    maria = demo_user(db, "maria.cash@example.com", "Мария Иванова")
    georgi = demo_user(db, "georgi.cash@example.com", "Георги Петров")
    petar = demo_user(db, "petar.cash@example.com", "Петър Николов")
    elena = demo_user(db, "elena.cash@example.com", "Елена Стоянова")
    make_manager(db, maria, condo)
    make_owner(db, georgi, find_unit(db, condo, "А", "2"))
    make_owner(db, petar, find_unit(db, condo, "А", "4"))
    make_tenant(db, elena, find_unit(db, condo, "А", "3"))
    offline = Person(full_name="Калоян Киков")
    db.add(offline)
    db.flush()
    from app.buildings.models import Ownership

    db.add(Ownership(unit_id=find_unit(db, condo, "А", "5").id, person_id=offline.id))
    db.commit()
    data = {
        "condo": str(condo.id),
        "building": str(condo.building_id),
        "manager": bearer(db, maria),
        "owner": bearer(db, georgi),
        "controller": bearer(db, petar),
        "tenant": bearer(db, elena),
        "unit5": str(find_unit(db, condo, "А", "5").id),
        "petar_person": None,
    }
    for category, cents in (("CLEANING", 500), ("ELEVATOR", 800)):
        body = {
            "category": category,
            "basis": "PER_UNIT",
            "amountCents": cents,
            "starts": this_month().isoformat(),
            "decision": "ОС 12.03.2026",
        }
        assert (
            client.post(
                f"/api/condominiums/{condo.id}/fee-rules", headers=data["manager"], json=body
            ).status_code
            == 201
        )
    return data


def upload(client, b, data=PDF):
    body = {"filename": "Фактура_4182.pdf", "contentType": "application/pdf", "data": data}
    return client.post(f"/api/condominiums/{b['condo']}/documents", headers=b["manager"], json=body)


def expense(client, b, **changes):
    """120 € by bank transfer, so a test needs no cash in the box first."""
    body = {
        "amountCents": 12000,
        "paidFrom": "ACCOUNT",
        "spentOn": this_month().isoformat(),
        "category": "MAINTENANCE",
        "supplier": "Електро Сервиз ЕООД",
        "eik": "204581337",
        "documentNo": "0000004182",
        "description": "Смяна на осветлението",
        **changes,
    }
    body = {key: value for key, value in body.items() if value is not ...}
    return client.post(f"/api/condominiums/{b['condo']}/expenses", headers=b["manager"], json=body)


def book(client, b, who="manager"):
    return client.get(f"/api/buildings/{b['building']}/cash?condominiumId={b['condo']}", headers=b[who])


def test_cash_income_pays_the_debt_and_numbers_receipts(client, b):
    """AT16: cash from an owner without an account lowers the debt, gets a receipt number, fills the box."""
    units = client.get(f"/api/condominiums/{b['condo']}/cash/units", headers=b["manager"]).json()
    five = next(u for u in units if u["unitId"] == b["unit5"])
    assert five == {
        "unitId": b["unit5"],
        "unitLabel": "Ап. 5 · Вход А",
        "payerName": "Калоян Киков",
        "registered": False,
    }
    unit = client.get(f"/api/condominiums/{b['condo']}/cash/units/{b['unit5']}", headers=b["manager"]).json()
    ids = [i["id"] for i in unit["finance"]["months"][0]["items"]]

    first = client.post(
        f"/api/condominiums/{b['condo']}/cash/incomes",
        headers=b["manager"],
        json={"unitId": b["unit5"], "chargeIds": ids[:1]},
    )
    assert first.status_code == 201
    second = client.post(
        f"/api/condominiums/{b['condo']}/cash/incomes",
        headers=b["manager"],
        json={"unitId": b["unit5"], "chargeIds": ids[1:]},
    ).json()
    assert (first.json()["number"], second["number"]) == (1, 2)
    assert second["payerName"] == "Калоян Киков" and second["receivedBy"] == "Мария Иванова"
    after = client.get(f"/api/condominiums/{b['condo']}/cash/units/{b['unit5']}", headers=b["manager"]).json()
    assert after["finance"]["dueCents"] == 0
    cash = book(client, b).json()
    assert cash["balanceCents"] == 1300 and cash["nextReceiptNumber"] == 3
    # Paying the same charges again is refused.
    again = client.post(
        f"/api/condominiums/{b['condo']}/cash/incomes",
        headers=b["manager"],
        json={"unitId": b["unit5"], "chargeIds": ids},
    )
    assert again.status_code == 409


def test_expense_without_document_waits_for_the_controller(client, db, b):
    """AT14: only with a reason and the craftsman's data, labelled, and above 100 € the controller decides."""
    no_doc = {"noDocument": True, "supplier": "Георги Колев · ел. техник", "documentNo": None, "eik": None}
    assert expense(client, b, **no_doc).status_code == 400  # no reason, no phone
    small = expense(
        client,
        b,
        **no_doc,
        amountCents=3500,
        noDocumentReason="Майстор без бележка",
        craftsmanPhone="0888123456",
    )
    assert small.status_code == 201 and small.json()["status"] == "RECORDED"
    big = expense(
        client, b, **no_doc, amountCents=15000, noDocumentReason="Спешен ремонт", craftsmanPhone="0888123456"
    ).json()
    assert big["status"] == "AWAITING_CONTROLLER" and not big["canDecide"]

    # The manager chooses Петър (a registered owner) as controller; nobody else can decide.
    choices = client.get(f"/api/condominiums/{b['condo']}/controller", headers=b["manager"]).json()
    petar = next(c for c in choices["candidates"] if c["name"] == "Петър Николов")
    assert all(c["name"] != "Мария Иванова" for c in choices["candidates"])  # not the manager herself
    put = client.put(
        f"/api/condominiums/{b['condo']}/controller",
        headers=b["manager"],
        json={"personId": petar["personId"]},
    )
    assert put.json()["current"]["name"] == "Петър Николов"
    assert (
        client.post(
            f"/api/expenses/{big['id']}/decision", headers=b["manager"], json={"approve": True}
        ).status_code
        == 403
    )
    waiting = client.get(f"/api/buildings/{b['building']}/expenses/awaiting", headers=b["controller"]).json()
    assert [w["id"] for w in waiting] == [big["id"]]
    decided = client.post(
        f"/api/expenses/{big['id']}/decision", headers=b["controller"], json={"approve": True}
    ).json()
    assert decided["status"] == "APPROVED" and decided["decidedBy"] == "Петър Николов"
    assert (
        client.post(
            f"/api/expenses/{big['id']}/decision", headers=b["controller"], json={"approve": False}
        ).status_code
        == 403
    )
    assert book(client, b).json()["undocumentedThisMonthCents"] == 18500
    # The controller sees the book but cannot write into it.
    assert book(client, b, "controller").json()["canRecord"] is False


def test_same_invoice_twice_gives_a_warning(client, b):
    """AT15: the same file or the same invoice number warns; saving needs an explicit yes."""
    first = upload(client, b).json()["id"]
    assert expense(client, b, documentId=first).status_code == 201
    second = upload(client, b).json()["id"]  # the same bytes again
    warned = expense(client, b, documentId=second, documentNo="999")
    assert warned.status_code == 409 and warned.json()["code"] == "DUPLICATE_DOCUMENT"
    other = upload(client, b, PDF_OTHER).json()["id"]
    same_number = expense(client, b, documentId=other)  # other file, same number and EIK
    assert same_number.status_code == 409
    assert expense(client, b, documentId=other, confirmDuplicate=True).status_code == 201


def test_records_are_reversed_never_changed(client, db, b):
    """AT17: a mistake is corrected with a reversal; both rows stay and the database refuses edits."""
    doc = upload(client, b).json()["id"]
    unit = client.get(f"/api/condominiums/{b['condo']}/cash/units/{b['unit5']}", headers=b["manager"]).json()
    ids = [i["id"] for i in unit["finance"]["months"][0]["items"]]
    receipt = client.post(
        f"/api/condominiums/{b['condo']}/cash/incomes",
        headers=b["manager"],
        json={"unitId": b["unit5"], "chargeIds": ids},
    ).json()
    spent = expense(client, b, documentId=doc, amountCents=1000, paidFrom="CASH").json()
    assert spent["paidFrom"] == "CASH"
    assert book(client, b).json()["balanceCents"] == 1300 - 1000

    for target in ({"expenseId": spent["id"]}, {"receiptId": receipt["id"]}):
        assert (
            client.post(
                "/api/cash/reversals", headers=b["owner"], json={**target, "reason": "Грешка"}
            ).status_code
            == 404
        )
        assert (
            client.post(
                "/api/cash/reversals", headers=b["manager"], json={**target, "reason": "Грешна сума"}
            ).status_code
            == 204
        )
        assert (
            client.post(
                "/api/cash/reversals", headers=b["manager"], json={**target, "reason": "Пак"}
            ).status_code
            == 409
        )

    cash = book(client, b).json()
    assert cash["balanceCents"] == 0
    assert [e["kind"] for e in cash["entries"]].count("REVERSAL") == 2
    assert {e["kind"] for e in cash["entries"] if e["reversed"]} == {"INCOME", "EXPENSE"}
    # The cash it took is owed again.
    again = client.get(f"/api/condominiums/{b['condo']}/cash/units/{b['unit5']}", headers=b["manager"]).json()
    assert again["finance"]["dueCents"] == 1300
    for statement in (
        "UPDATE expenses SET amount_cents = 1",
        "DELETE FROM cash_receipts",
        "DELETE FROM reversals",
    ):
        with pytest.raises(DBAPIError):
            db.execute(text(statement))
        db.rollback()


def take_cash(client, b):
    """13 € in cash from ап. 5."""
    unit = client.get(f"/api/condominiums/{b['condo']}/cash/units/{b['unit5']}", headers=b["manager"]).json()
    ids = [i["id"] for i in unit["finance"]["months"][0]["items"]]
    return client.post(
        f"/api/condominiums/{b['condo']}/cash/incomes",
        headers=b["manager"],
        json={"unitId": b["unit5"], "chargeIds": ids},
    ).json()


def test_the_cash_box_never_goes_below_zero(client, b):
    doc = upload(client, b).json()["id"]
    receipt = take_cash(client, b)

    def spend(cents, **changes):
        return expense(client, b, documentId=doc, amountCents=cents, confirmDuplicate=True, **changes)

    refused = spend(1301, paidFrom="CASH")
    assert refused.status_code == 400
    assert "13,00 €" in refused.json()["fields"]["amountCents"]
    # An app from before the choice sends no source: its form was „Разход в брой“.
    assert spend(1301, paidFrom=...).status_code == 400
    paid = spend(1300, paidFrom="CASH")
    assert paid.status_code == 201 and book(client, b).json()["balanceCents"] == 0
    # The receipt whose money is already spent waits for the expense to be reversed first.
    reverse = {"receiptId": receipt["id"], "reason": "Грешка"}
    blocked = client.post("/api/cash/reversals", headers=b["manager"], json=reverse)
    assert blocked.status_code == 409 and book(client, b).json()["balanceCents"] == 0
    for target in ({"expenseId": paid.json()["id"]}, {"receiptId": receipt["id"]}):
        done = client.post("/api/cash/reversals", headers=b["manager"], json={**target, "reason": "Грешка"})
        assert done.status_code == 204
    assert book(client, b).json()["balanceCents"] == 0


def test_an_expense_from_the_account_stays_out_of_the_cash_book(client, b):
    take_cash(client, b)
    doc = upload(client, b).json()["id"]
    spent = expense(client, b, documentId=doc).json()
    cash = book(client, b).json()
    assert cash["balanceCents"] == 1300 and [e["kind"] for e in cash["entries"]] == ["INCOME"]
    url = f"/api/buildings/{b['building']}/finance/history?condominiumId={b['condo']}"
    history = client.get(url, headers=b["manager"]).json()
    assert (history["cashCents"], history["accountCents"]) == (1300, -12000)
    assert sum(f["balanceCents"] for f in history["funds"]) == 1300 - 12000
    done = client.post(
        "/api/cash/reversals", headers=b["manager"], json={"expenseId": spent["id"], "reason": "Грешка"}
    )
    assert done.status_code == 204
    assert [e["kind"] for e in book(client, b).json()["entries"]] == ["INCOME"]


def test_owners_see_and_dispute_expenses_but_not_the_book(client, b):
    doc = upload(client, b).json()["id"]
    spent = expense(client, b, documentId=doc).json()
    month = this_month().isoformat()
    rows = client.get(
        f"/api/buildings/{b['building']}/expenses?condominiumId={b['condo']}&month={month}",
        headers=b["owner"],
    ).json()
    assert [r["id"] for r in rows] == [spent["id"]]
    assert book(client, b, "owner").status_code == 404  # incomes name apartments (REG04)
    assert client.get(f"/api/documents/{doc}", headers=b["owner"]).content.startswith(b"%PDF")

    detail = client.get(f"/api/expenses/{spent['id']}", headers=b["owner"]).json()
    assert detail["canDispute"] and not detail["canReverse"]
    # A tenant sees it but only owners dispute.
    assert (
        client.post(
            f"/api/expenses/{spent['id']}/disputes", headers=b["tenant"], json={"text": "Скъпо"}
        ).status_code
        == 403
    )
    disputed = client.post(
        f"/api/expenses/{spent['id']}/disputes", headers=b["owner"], json={"text": "Твърде скъпо"}
    ).json()
    assert disputed["disputes"][0]["author"] == "Георги Петров"
    report = client.get(
        f"/api/buildings/{b['building']}/finance/report?condominiumId={b['condo']}", headers=b["owner"]
    ).json()
    assert report["expensesCents"] == 12000 and report["expenses"][0]["category"] == "MAINTENANCE"


def test_a_month_with_expenses_but_no_charges_is_in_the_report(client, b):
    later = next_month(next_month(this_month()))  # no fees are issued for it
    doc = upload(client, b).json()["id"]
    assert expense(client, b, documentId=doc, spentOn=later.isoformat()).status_code == 201
    url = f"/api/buildings/{b['building']}/finance/report?condominiumId={b['condo']}"
    report = client.get(url, headers=b["owner"]).json()
    assert report["periods"][0] == later.isoformat()
    assert report["period"] == later.isoformat() and report["expensesCents"] == 12000


def test_files_and_the_repair_fund_are_checked(client, b):
    fake = base64.b64encode(b"MZ not a pdf").decode()
    assert upload(client, b, fake).status_code == 400
    doc = upload(client, b).json()["id"]
    assert expense(client, b, documentId=doc, category="REPAIR_FUND").status_code == 400
    fund = expense(
        client, b, documentId=doc, category="REPAIR_FUND", assemblyDecision="ОС от 12.10.2026, т. 3"
    ).json()
    history = client.get(
        f"/api/buildings/{b['building']}/finance/history?condominiumId={b['condo']}", headers=b["manager"]
    ).json()
    assert {f["fund"]: f["balanceCents"] for f in history["funds"]}["REPAIR"] == -fund["amountCents"]
    # An address without the condominium (opened by hand, a reload) gets the one the user manages.
    bare = client.get(f"/api/buildings/{b['building']}/finance/history", headers=b["manager"])
    assert bare.status_code == 200 and bare.json() == history
    # Where the money is: the expense was paid from the account and the cash box was not touched.
    assert history["accountCents"] == -12000
    assert (
        history["cashCents"]
        == client.get(f"/api/buildings/{b['building']}/finance/manage", headers=b["manager"]).json()[
            "cashBalanceCents"
        ]
    )
    manage = client.get(f"/api/buildings/{b['building']}/finance/manage", headers=b["manager"]).json()
    assert manage["cashBalanceCents"] == 0
