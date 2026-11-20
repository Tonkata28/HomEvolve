"""The cash book against the real PostgreSQL test database: acceptance tests AT14–AT17."""

import base64

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.auth import sessions
from app.buildings.models import ManagementMode, Person
from app.buildings.setup import find_unit
from app.finance.charges import this_month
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
    body = {
        "amountCents": 12000,
        "spentOn": this_month().isoformat(),
        "category": "MAINTENANCE",
        "supplier": "Електро Сервиз ЕООД",
        "eik": "204581337",
        "documentNo": "0000004182",
        "description": "Смяна на осветлението",
        # These tests are about other rules; the low-cash warning has its own test below.
        "confirmLowCash": True,
        **changes,
    }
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
    spent = expense(client, b, documentId=doc).json()
    unit = client.get(f"/api/condominiums/{b['condo']}/cash/units/{b['unit5']}", headers=b["manager"]).json()
    ids = [i["id"] for i in unit["finance"]["months"][0]["items"]]
    receipt = client.post(
        f"/api/condominiums/{b['condo']}/cash/incomes",
        headers=b["manager"],
        json={"unitId": b["unit5"], "chargeIds": ids},
    ).json()
    assert book(client, b).json()["balanceCents"] == 1300 - 12000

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
    manage = client.get(f"/api/buildings/{b['building']}/finance/manage", headers=b["manager"]).json()
    assert manage["cashBalanceCents"] == -12000


def test_the_craftsman_name_is_optional_without_a_document_but_not_the_supplier_on_an_invoice(client, b):
    no_doc = {
        "noDocument": True,
        "supplier": None,
        "documentNo": None,
        "eik": None,
        "amountCents": 2000,
        "noDocumentReason": "Майстор без бележка",
        "craftsmanPhone": "0888123456",
        "description": "Смяна на крушка",
    }
    saved = expense(client, b, **no_doc)
    assert saved.status_code == 201 and saved.json()["supplier"] is None
    # Without a name the book shows what was done.
    titles = [entry["title"] for entry in book(client, b).json()["entries"]]
    assert "Смяна на крушка" in titles

    missing = expense(client, b, supplier="  ")
    assert missing.status_code == 400 and missing.json()["fields"] == {"supplier": "Въведи доставчика"}


def test_a_receipt_is_a_pdf_for_the_payer_and_the_management_only(client, b):
    unit = client.get(f"/api/condominiums/{b['condo']}/cash/units/{b['unit5']}", headers=b["manager"]).json()
    ids = [i["id"] for i in unit["finance"]["months"][0]["items"]]
    receipt = client.post(
        f"/api/condominiums/{b['condo']}/cash/incomes",
        headers=b["manager"],
        json={"unitId": b["unit5"], "chargeIds": ids},
    ).json()
    pdf = client.get(f"/api/cash/receipts/{receipt['id']}/receipt.pdf", headers=b["manager"])
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF") and "razpiska-000001.pdf" in pdf.headers["content-disposition"]
    # Ап. 5 is not Георги's: he cannot read someone else's receipt.
    assert (
        client.get(f"/api/cash/receipts/{receipt['id']}/receipt.pdf", headers=b["owner"]).status_code == 404
    )


def test_an_expense_larger_than_the_cash_box_is_a_warning_not_a_refusal(client, b):
    unit = client.get(f"/api/condominiums/{b['condo']}/cash/units/{b['unit5']}", headers=b["manager"]).json()
    ids = [i["id"] for i in unit["finance"]["months"][0]["items"]]
    client.post(
        f"/api/condominiums/{b['condo']}/cash/incomes",
        headers=b["manager"],
        json={"unitId": b["unit5"], "chargeIds": ids},
    )  # 13,00 € in the box
    cash = {"noDocument": True, "noDocumentReason": "Без бележка", "craftsmanPhone": "0888123456"}
    small = expense(client, b, amountCents=1000, confirmLowCash=False, **cash)
    assert small.status_code == 201, small.json()  # 3,00 € left

    warned = expense(client, b, amountCents=2000, confirmLowCash=False, **cash)
    assert warned.status_code == 409 and warned.json()["code"] == "LOW_CASH"
    assert warned.json()["fields"]["_"] == (
        "В касата има 3,00 €, а разходът е 20,00 €. След него наличността ще е −17,00 €."
    )
    assert book(client, b).json()["balanceCents"] == 300  # nothing was written

    confirmed = expense(client, b, amountCents=2000, confirmLowCash=True, **cash)
    assert confirmed.status_code == 201
    assert book(client, b).json()["balanceCents"] == -1700


def opening(client, b, who="manager", **changes):
    body = {
        "amountCents": 25000,
        "asOf": "2026-10-31",
        "fund": "MAINTENANCE",
        "note": "Предадени от Иван",
        **changes,
    }
    return client.post(f"/api/condominiums/{b['condo']}/cash/opening-balance", headers=b[who], json=body)


def history(client, b):
    return client.get(
        f"/api/buildings/{b['building']}/finance/history?condominiumId={b['condo']}", headers=b["manager"]
    )


def test_the_opening_balance_is_entered_once_and_counts_everywhere(client, db, b):
    """3.1: a building that already had cash enters it once; the book, the funds and the
    low-cash warning count it; a wrong one is reversed and entered again, never edited."""
    assert book(client, b).json()["openingBalance"] is None
    assert opening(client, b, who="owner").status_code == 404
    assert opening(client, b, who="controller").status_code == 404
    assert opening(client, b, asOf="2999-01-01").json()["fields"] == {
        "asOf": "Датата не може да е в бъдещето"
    }
    assert opening(client, b, amountCents=0).status_code == 400
    assert opening(client, b, fund="OTHER").status_code == 400

    first = opening(client, b)
    assert first.status_code == 201, first.json()
    first = first.json()
    assert first["createdBy"] == "Мария Иванова" and first["canReverse"] is True
    again = opening(client, b, amountCents=100)
    assert again.status_code == 409
    assert again.json()["fields"]["_"] == "Началната наличност вече е въведена. Сторнирай я, ако е грешна."

    cash = book(client, b).json()
    assert cash["balanceCents"] == 25000
    assert cash["openingBalance"]["id"] == first["id"]
    row = next(e for e in cash["entries"] if e["kind"] == "OPENING")
    assert row["title"] == "Начална наличност"
    assert row["detail"] == "Предадени от Иван · Мария И."
    assert row["amountCents"] == 25000 and row["createdAt"].startswith("2026-10-31")
    # The controller sees the book and the record but cannot reverse it; owners see neither.
    choices = client.get(f"/api/condominiums/{b['condo']}/controller", headers=b["manager"]).json()
    petar = next(c for c in choices["candidates"] if c["name"] == "Петър Николов")
    client.put(
        f"/api/condominiums/{b['condo']}/controller",
        headers=b["manager"],
        json={"personId": petar["personId"]},
    )
    assert book(client, b, "controller").json()["openingBalance"]["canReverse"] is False
    seen = client.get(f"/api/cash/opening-balances/{first['id']}", headers=b["controller"])
    assert seen.status_code == 200 and seen.json()["canReverse"] is False
    assert client.get(f"/api/cash/opening-balances/{first['id']}", headers=b["owner"]).status_code == 404

    # The funds of the history count it in the fund the manager named.
    funds = {f["fund"]: f["balanceCents"] for f in history(client, b).json()["funds"]}
    assert funds == {"REPAIR": 0, "MAINTENANCE": 25000}
    management = client.get(
        f"/api/buildings/{b['building']}/finance/manage?condominiumId={b['condo']}", headers=b["manager"]
    ).json()
    assert management["cashBalanceCents"] == 25000

    # The low-cash warning: 120 € from 250 € is no warning; another 200 € is.
    spent = expense(client, b, confirmLowCash=False, documentId=upload(client, b).json()["id"])
    assert spent.status_code == 201, spent.json()
    warned = expense(
        client,
        b,
        amountCents=20000,
        documentNo="0000009999",
        confirmLowCash=False,
        documentId=upload(client, b, PDF_OTHER).json()["id"],
    )
    assert warned.json()["code"] == "LOW_CASH"
    assert warned.json()["fields"]["_"].startswith("В касата има 130,00 €")

    # A wrong amount: reversed with a reason, then entered again. Both rows stay.
    reversed_ = client.post(
        "/api/cash/reversals",
        headers=b["manager"],
        json={"openingBalanceId": first["id"], "reason": "Грешна сума"},
    )
    assert reversed_.status_code == 204
    cash = book(client, b).json()
    assert cash["openingBalance"] is None and cash["balanceCents"] == -12000
    reversal = next(e for e in cash["entries"] if e["kind"] == "REVERSAL")
    assert reversal["title"] == "Сторно на началната наличност" and reversal["amountCents"] == -25000
    assert reversal["targetId"] == first["id"]
    detail = client.get(f"/api/cash/opening-balances/{first['id']}", headers=b["manager"]).json()
    assert detail["reversedReason"] == "Грешна сума" and detail["canReverse"] is False

    second = opening(client, b, amountCents=30000, fund="REPAIR", note=None)
    assert second.status_code == 201
    cash = book(client, b).json()
    assert cash["balanceCents"] == 30000 - 12000
    assert [e["kind"] for e in cash["entries"]].count("OPENING") == 2
    funds = {f["fund"]: f["balanceCents"] for f in history(client, b).json()["funds"]}
    assert funds == {"REPAIR": 30000, "MAINTENANCE": -12000}

    for statement in (
        "UPDATE cash_opening_balances SET amount_cents = 1",
        "DELETE FROM cash_opening_balances",
    ):
        with pytest.raises(DBAPIError):
            db.execute(text(statement))
        db.rollback()
