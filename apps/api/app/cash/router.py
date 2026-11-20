"""HTTP endpoints of the cash book. Each one only calls the service."""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session as DbSession

from app.auth.router import CurrentUser
from app.cash import service
from app.cash.schemas import (
    CashBookOut,
    CashUnitFinanceOut,
    CashUnitOut,
    ControllerIn,
    ControllerOut,
    DecisionIn,
    DisputeIn,
    DocumentIn,
    DocumentOut,
    ExpenseIn,
    ExpenseOut,
    ExpenseRowOut,
    IncomeIn,
    OpeningBalanceIn,
    OpeningBalanceOut,
    ReceiptOut,
    ReversalIn,
)
from app.db import get_db

router = APIRouter(tags=["cash"])

Db = Annotated[DbSession, Depends(get_db)]
Condominium = Annotated[uuid.UUID, Query(alias="condominiumId")]


@router.get("/buildings/{building_id}/cash")
def cash_book(building_id: uuid.UUID, condominium_id: Condominium, user: CurrentUser, db: Db) -> CashBookOut:
    return service.cash_book(db, user, building_id, condominium_id)


@router.get("/buildings/{building_id}/expenses")
def expenses(
    building_id: uuid.UUID,
    condominium_id: Condominium,
    month: Annotated[date, Query(alias="month")],
    user: CurrentUser,
    db: Db,
) -> list[ExpenseRowOut]:
    return service.expense_rows(db, user, building_id, condominium_id, month)


@router.get("/buildings/{building_id}/expenses/awaiting")
def awaiting(building_id: uuid.UUID, user: CurrentUser, db: Db) -> list[ExpenseRowOut]:
    return service.awaiting_controller(db, user, building_id)


@router.get("/condominiums/{condominium_id}/cash/units")
def cash_units(condominium_id: uuid.UUID, user: CurrentUser, db: Db) -> list[CashUnitOut]:
    return service.cash_units(db, user, condominium_id)


@router.get("/condominiums/{condominium_id}/cash/units/{unit_id}")
def cash_unit(condominium_id: uuid.UUID, unit_id: uuid.UUID, user: CurrentUser, db: Db) -> CashUnitFinanceOut:
    return service.cash_unit_finance(db, user, condominium_id, unit_id)


@router.post("/condominiums/{condominium_id}/cash/opening-balance", status_code=201)
def record_opening_balance(
    condominium_id: uuid.UUID, body: OpeningBalanceIn, user: CurrentUser, db: Db
) -> OpeningBalanceOut:
    return service.record_opening_balance(db, user, condominium_id, body)


@router.get("/cash/opening-balances/{opening_id}")
def opening_balance(opening_id: uuid.UUID, user: CurrentUser, db: Db) -> OpeningBalanceOut:
    return service.get_opening_balance(db, user, opening_id)


@router.post("/condominiums/{condominium_id}/cash/incomes", status_code=201)
def record_income(condominium_id: uuid.UUID, body: IncomeIn, user: CurrentUser, db: Db) -> ReceiptOut:
    return service.record_income(db, user, condominium_id, body)


@router.get("/cash/receipts/{receipt_id}/receipt.pdf")
def receipt_pdf(receipt_id: uuid.UUID, user: CurrentUser, db: Db) -> Response:
    content, name = service.receipt_pdf(db, user, receipt_id)
    return Response(
        content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{name}"', "Cache-Control": "private, no-store"},
    )


@router.get("/cash/receipts/{receipt_id}")
def receipt(receipt_id: uuid.UUID, user: CurrentUser, db: Db) -> ReceiptOut:
    return service.get_receipt(db, user, receipt_id)


@router.post("/condominiums/{condominium_id}/documents", status_code=201)
def upload_document(condominium_id: uuid.UUID, body: DocumentIn, user: CurrentUser, db: Db) -> DocumentOut:
    return service.upload_document(db, user, condominium_id, body)


@router.get("/documents/{document_id}")
def document(document_id: uuid.UUID, user: CurrentUser, db: Db) -> Response:
    file = service.get_document(db, user, document_id)
    return Response(
        file.data,
        media_type=file.content_type,
        headers={
            "Content-Disposition": f'inline; filename="{file.id}"',
            "Cache-Control": "private, max-age=3600",
        },
    )


@router.post("/condominiums/{condominium_id}/expenses", status_code=201)
def record_expense(condominium_id: uuid.UUID, body: ExpenseIn, user: CurrentUser, db: Db) -> ExpenseOut:
    return service.record_expense(db, user, condominium_id, body)


@router.get("/expenses/{expense_id}")
def expense(expense_id: uuid.UUID, user: CurrentUser, db: Db) -> ExpenseOut:
    return service.get_expense(db, user, expense_id)


@router.post("/expenses/{expense_id}/disputes", status_code=201)
def dispute(expense_id: uuid.UUID, body: DisputeIn, user: CurrentUser, db: Db) -> ExpenseOut:
    return service.dispute_expense(db, user, expense_id, body.text)


@router.post("/expenses/{expense_id}/decision")
def decide(expense_id: uuid.UUID, body: DecisionIn, user: CurrentUser, db: Db) -> ExpenseOut:
    return service.decide_expense(db, user, expense_id, body.approve)


@router.post("/cash/reversals", status_code=204)
def reverse(body: ReversalIn, user: CurrentUser, db: Db) -> None:
    service.reverse(db, user, body)


@router.get("/condominiums/{condominium_id}/controller")
def controller(condominium_id: uuid.UUID, user: CurrentUser, db: Db) -> ControllerOut:
    return service.controller(db, user, condominium_id)


@router.put("/condominiums/{condominium_id}/controller")
def set_controller(condominium_id: uuid.UUID, body: ControllerIn, user: CurrentUser, db: Db) -> ControllerOut:
    return service.set_controller(db, user, condominium_id, body)
