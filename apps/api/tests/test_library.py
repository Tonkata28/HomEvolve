"""The documents hub and the offers (DOC01) against the real PostgreSQL test database."""

import base64

import pytest
from sqlalchemy import select

from app.auth import sessions
from app.auth.models import User
from app.buildings.access import can_pay
from app.buildings.models import Building, ManagementMode
from app.buildings.setup import find_unit
from app.cash.models import CashReceipt
from app.seed import (
    create_building,
    demo_user,
    make_manager,
    make_owner,
    seed,
    seed_cash,
    seed_community,
    seed_finance,
    three_per_floor,
)

PDF = base64.b64encode(b"%PDF-1.4 a test offer").decode()


def bearer(db, user):
    return {"Authorization": "Bearer " + sessions.create_session(db, user, None).access_token}


@pytest.fixture
def b(db):
    """Entrances А and Б managed separately: Мария manages А, Иван manages Б; Георги owns ап. 2 in А."""
    condos = create_building(
        db,
        name="Документи",
        address="ул. Документи 4",
        city="Русе",
        mode=ManagementMode.SEPARATE,
        entrances={"А": three_per_floor(3), "Б": three_per_floor(3)},
        codes={"А": "LIBRARYA", "Б": "LIBRARYB"},
    )
    people = {
        "maria": demo_user(db, "maria.lib@example.com", "Мария Иванова"),
        "ivan": demo_user(db, "ivan.lib@example.com", "Иван Димитров"),
        "georgi": demo_user(db, "georgi.lib@example.com", "Георги Петров"),
        "stranger": demo_user(db, "stranger.lib@example.com", "Външен Човек"),
    }
    make_manager(db, people["maria"], condos["А"])
    make_manager(db, people["ivan"], condos["Б"])
    make_owner(db, people["georgi"], find_unit(db, condos["А"], "А", "2"))
    db.commit()
    data = {name: bearer(db, user) for name, user in people.items()}
    data |= {"building": str(condos["А"].building_id), "a": str(condos["А"].id), "b": str(condos["Б"].id)}
    return data


def upload(client, b, who="maria", condo="a"):
    body = {"filename": "file.pdf", "contentType": "application/pdf", "data": PDF}
    response = client.post(f"/api/condominiums/{b[condo]}/documents", headers=b[who], json=body)
    assert response.status_code == 201
    return response.json()["id"]


def shelves(client, b, who):
    hub = client.get(f"/api/buildings/{b['building']}/library", headers=b[who]).json()
    return {s["key"]: s["count"] for s in hub["shelves"]}, hub


def test_the_manager_puts_up_a_document_and_the_residents_see_it(client, b):
    document = upload(client, b)
    body = {"category": "RULES", "title": "Правилник за вътрешния ред", "documentId": document}
    added = client.post(f"/api/condominiums/{b['a']}/library", headers=b["maria"], json=body)
    assert added.status_code == 201

    counts, hub = shelves(client, b, "georgi")
    assert counts["RULES"] == 1 and counts["TECHNICAL"] == 0
    assert hub["managed"] == []
    [item] = client.get(f"/api/buildings/{b['building']}/library/RULES", headers=b["georgi"]).json()
    assert (item["title"], item["canRemove"]) == ("Правилник за вътрешния ред", False)
    assert client.get(f"/api/documents/{item['documentId']}", headers=b["georgi"]).content.startswith(b"%PDF")

    # The manager of entrance Б does not see entrance А's papers, and a stranger sees nothing.
    assert shelves(client, b, "ivan")[0]["RULES"] == 0
    assert client.get(f"/api/buildings/{b['building']}/library", headers=b["stranger"]).status_code == 404

    # Only the manager uploads and takes down.
    assert (
        client.post(f"/api/condominiums/{b['a']}/library", headers=b["georgi"], json=body).status_code == 403
    )
    assert client.delete(f"/api/library/{item['id']}", headers=b["georgi"]).status_code == 403
    assert client.delete(f"/api/library/{item['id']}", headers=b["maria"]).status_code == 204
    assert shelves(client, b, "georgi")[0]["RULES"] == 0


def test_a_file_of_another_entrance_cannot_be_put_on_the_shelf(client, b):
    foreign = upload(client, b, "ivan", "b")
    body = {"category": "TECHNICAL", "title": "Паспорт на асансьора", "documentId": foreign}
    response = client.post(f"/api/condominiums/{b['a']}/library", headers=b["maria"], json=body)
    assert response.status_code == 400 and "documentId" in response.json()["fields"]


def test_offers_are_grouped_the_lowest_is_marked_and_one_is_chosen(client, b):
    topic = client.post(
        f"/api/condominiums/{b['a']}/offer-topics",
        headers=b["maria"],
        json={"title": "Ремонт на покрива", "note": "за събранието на 12 февруари"},
    ).json()
    for company, cents in (("Строй Инвест ЕООД", 480_000), ("Покриви Пловдив ООД", 435_000)):
        body = {
            "company": company,
            "amountCents": cents,
            "validUntil": "2026-12-31",
            "documentId": upload(client, b),
        }
        assert (
            client.post(f"/api/offer-topics/{topic['id']}/offers", headers=b["maria"], json=body).status_code
            == 201
        )
    assert (
        client.post(
            f"/api/offer-topics/{topic['id']}/offers",
            headers=b["georgi"],
            json={"company": "Моята фирма", "amountCents": 100},
        ).status_code
        == 403
    )

    [seen] = client.get(f"/api/buildings/{b['building']}/offers", headers=b["georgi"]).json()
    assert seen["canManage"] is False and seen["note"] == "за събранието на 12 февруари"
    assert [(o["company"], o["lowest"], o["chosen"]) for o in seen["offers"]] == [
        ("Покриви Пловдив ООД", True, False),
        ("Строй Инвест ЕООД", False, False),
    ]

    first, second = seen["offers"]
    client.post(
        f"/api/offers/{second['id']}/choose", headers=b["maria"], json={"note": "договор от 10 октомври"}
    )
    chosen = client.post(f"/api/offers/{first['id']}/choose", headers=b["maria"], json={}).json()
    assert [o["chosen"] for o in chosen["offers"]] == [True, False]  # the mark moved
    assert client.post(f"/api/offers/{first['id']}/choose", headers=b["georgi"], json={}).status_code == 403
    assert client.get(f"/api/buildings/{b['building']}/offers", headers=b["stranger"]).status_code == 404

    counts, hub = shelves(client, b, "georgi")
    assert counts["OFFERS"] == 2
    assert hub["recent"][0]["shelf"] == "OFFERS"


def test_my_documents_are_only_the_receipts_of_my_own_apartments(client, db):
    seed(db)
    seed_finance(db)
    seed_cash(db)
    seed_community(db)
    users = {
        email: db.scalar(select(User).where(User.email == email))
        for email in ("upravitel@example.com", "sobstvenik@example.com", "naematel@example.com")
    }
    headers = {email: bearer(db, user) for email, user in users.items()}
    izgrev = db.scalar(select(Building).where(Building.name == "Блок „Изгрев“"))

    # The manager takes cash for ап. 3, which Георги owns and Елена rents.
    [unit] = client.get(
        f"/api/buildings/{izgrev.id}/finance/me", headers=headers["sobstvenik@example.com"]
    ).json()["units"]
    charges = [item["id"] for month in unit["months"] for item in month["items"] if item["dueCents"] > 0]
    receipt = client.post(
        f"/api/condominiums/{unit['condominiumId']}/cash/incomes",
        headers=headers["upravitel@example.com"],
        json={"unitId": unit["unitId"], "chargeIds": charges[:1]},
    )
    assert receipt.status_code == 201

    def mine(email):
        response = client.get(f"/api/buildings/{izgrev.id}/library/MINE", headers=headers[email])
        return [item["receiptId"] for item in response.json()]

    assert mine("sobstvenik@example.com") == [receipt.json()["id"]]
    # The payers also hear about it in the bell; the manager who took the money does not.
    for email in ("sobstvenik@example.com", "naematel@example.com"):
        bell = client.get("/api/notifications", headers=headers[email]).json()["items"]
        assert [n["params"]["receiptId"] for n in bell if n["kind"] == "CASH_RECEIPT"] == [
            receipt.json()["id"]
        ]
    manager_bell = client.get("/api/notifications", headers=headers["upravitel@example.com"]).json()["items"]
    assert not [n for n in manager_bell if n["kind"] == "CASH_RECEIPT"]
    assert mine("naematel@example.com") == [receipt.json()["id"]]
    # The manager owns nothing in „Изгрев“: the receipts of others are not "my documents".
    assert mine("upravitel@example.com") == []
    for receipt_id in mine("sobstvenik@example.com"):
        assert can_pay(db, users["sobstvenik@example.com"], db.get(CashReceipt, receipt_id).unit_id)

    # The published protocol of „Изгрев“ is on its shelf.
    protocols = client.get(
        f"/api/buildings/{izgrev.id}/library/PROTOCOLS", headers=headers["sobstvenik@example.com"]
    ).json()
    assert protocols and all(p["meetingId"] for p in protocols)


def test_the_manager_uploads_to_every_shelf_and_removes_only_what_was_uploaded(client, b):
    for category in ("PROTOCOLS", "FINANCE", "RULES", "TECHNICAL"):
        body = {"category": category, "title": f"Качено {category}", "documentId": upload(client, b)}
        assert (
            client.post(f"/api/condominiums/{b['a']}/library", headers=b["maria"], json=body).status_code
            == 201
        )
    counts, hub = shelves(client, b, "georgi")
    assert [counts[k] for k in ("PROTOCOLS", "FINANCE", "RULES", "TECHNICAL")] == [1, 1, 1, 1]
    assert {i["shelf"] for i in hub["recent"]} == {"PROTOCOLS", "FINANCE", "RULES", "TECHNICAL"}

    [protocol] = client.get(f"/api/buildings/{b['building']}/library/PROTOCOLS", headers=b["maria"]).json()
    assert protocol["canRemove"] is True
    assert client.delete(f"/api/library/{protocol['id']}", headers=b["maria"]).status_code == 204
    assert shelves(client, b, "georgi")[0]["PROTOCOLS"] == 0
    # "My documents" are made by the cash book, never uploaded.
    body = {"category": "MINE", "title": "Разписка", "documentId": upload(client, b)}
    assert (
        client.post(f"/api/condominiums/{b['a']}/library", headers=b["maria"], json=body).status_code == 400
    )


def test_an_offer_can_be_removed_and_the_empty_job_goes_with_it(client, b):
    topic = client.post(
        f"/api/condominiums/{b['a']}/offer-topics", headers=b["maria"], json={"title": "Боядисване"}
    ).json()
    for company in ("Първа ООД", "Втора ООД"):
        client.post(
            f"/api/offer-topics/{topic['id']}/offers",
            headers=b["maria"],
            json={"company": company, "amountCents": 10_000},
        )
    [seen] = client.get(f"/api/buildings/{b['building']}/offers", headers=b["georgi"]).json()
    first, second = seen["offers"]
    assert client.delete(f"/api/offers/{first['id']}", headers=b["georgi"]).status_code == 403
    assert client.delete(f"/api/offers/{first['id']}", headers=b["maria"]).status_code == 204
    [left] = client.get(f"/api/buildings/{b['building']}/offers", headers=b["georgi"]).json()
    assert [o["company"] for o in left["offers"]] == [second["company"]]
    assert client.post(f"/api/offers/{first['id']}/choose", headers=b["maria"], json={}).status_code == 404

    assert client.delete(f"/api/offers/{second['id']}", headers=b["maria"]).status_code == 204
    assert client.get(f"/api/buildings/{b['building']}/offers", headers=b["georgi"]).json() == []
    assert shelves(client, b, "georgi")[0]["OFFERS"] == 0
