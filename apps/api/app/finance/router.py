"""HTTP endpoints for fees, charges, payments and reports. Each one only calls a service."""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from sqlalchemy.orm import Session as DbSession

from app.auth.router import CurrentUser
from app.db import get_db
from app.finance import annual, charges, payers, payments, reminders, reports
from app.finance.payments import Gateway, get_gateway
from app.finance.schemas import (
    BasisChangeIn,
    BasisChangeOut,
    CheckoutOut,
    FeePayersIn,
    FeePayersOut,
    FeeRuleIn,
    FeeRuleOut,
    GeneratedOut,
    GenerateIn,
    HistoryOut,
    ManagementFinanceOut,
    MyFinanceOut,
    PaymentIn,
    PaymentOut,
    RemindedOut,
    ReportOut,
)
from app.rate_limit import sensitive_limit

router = APIRouter(tags=["finance"])

Db = Annotated[DbSession, Depends(get_db)]
Pay = Annotated[Gateway, Depends(get_gateway)]
CondominiumParam = Annotated[uuid.UUID | None, Query(alias="condominiumId")]
MonthParam = Annotated[date | None, Query(alias="month")]


@router.get("/buildings/{building_id}/finance/me")
def my_finance(building_id: uuid.UUID, user: CurrentUser, db: Db) -> MyFinanceOut:
    return reports.my_finance(db, user, building_id)


@router.get("/buildings/{building_id}/finance/manage")
def management(
    building_id: uuid.UUID, user: CurrentUser, db: Db, condominium_id: CondominiumParam = None
) -> ManagementFinanceOut:
    return reports.management(db, user, building_id, condominium_id)


@router.get("/buildings/{building_id}/finance/history")
def history(
    building_id: uuid.UUID, user: CurrentUser, db: Db, condominium_id: CondominiumParam = None
) -> HistoryOut:
    # Without a condominium (an address opened by hand, a reload): the first one the user manages.
    return reports.history(db, user, building_id, condominium_id)


@router.get("/buildings/{building_id}/finance/report")
def report(
    building_id: uuid.UUID,
    condominium_id: Annotated[uuid.UUID, Query(alias="condominiumId")],
    user: CurrentUser,
    db: Db,
    month: MonthParam = None,
) -> ReportOut:
    return reports.report(db, user, building_id, condominium_id, month)


@router.get("/buildings/{building_id}/finance/report.csv")
def report_csv(
    building_id: uuid.UUID,
    condominium_id: Annotated[uuid.UUID, Query(alias="condominiumId")],
    month: Annotated[date, Query(alias="month")],
    user: CurrentUser,
    db: Db,
) -> Response:
    body = reports.report_csv(db, user, building_id, condominium_id, month)
    name = f"homevolve-{month:%Y-%m}.csv"
    return Response(
        body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.get("/buildings/{building_id}/finance/annual.pdf")
def annual_report(
    building_id: uuid.UUID,
    condominium_id: Annotated[uuid.UUID, Query(alias="condominiumId")],
    year: Annotated[int, Query(ge=2000, le=2100)],
    user: CurrentUser,
    db: Db,
) -> Response:
    return Response(
        annual.annual_pdf(db, user, building_id, condominium_id, year),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="godishen-otchet-{year}.pdf"'},
    )


@router.get("/condominiums/{condominium_id}/fee-rules")
def fee_rules(condominium_id: uuid.UUID, user: CurrentUser, db: Db) -> list[FeeRuleOut]:
    return charges.list_rules(db, user, condominium_id)


@router.post("/condominiums/{condominium_id}/fee-rules", status_code=201)
def save_fee_rule(condominium_id: uuid.UUID, body: FeeRuleIn, user: CurrentUser, db: Db) -> FeeRuleOut:
    return charges.save_rule(db, user, condominium_id, body)


@router.post("/condominiums/{condominium_id}/fee-rules/basis")
def change_basis(condominium_id: uuid.UUID, body: BasisChangeIn, user: CurrentUser, db: Db) -> BasisChangeOut:
    """„Общо правило“: preview or apply one way of splitting for many categories."""
    return charges.change_basis(db, user, condominium_id, body)


@router.delete("/fee-rules/{rule_id}", status_code=204)
def stop_fee_rule(rule_id: uuid.UUID, user: CurrentUser, db: Db) -> None:
    charges.stop_rule(db, user, rule_id)


@router.post("/condominiums/{condominium_id}/charges/generate")
def generate(condominium_id: uuid.UUID, body: GenerateIn, user: CurrentUser, db: Db) -> GeneratedOut:
    return GeneratedOut(created=charges.generate_for_manager(db, user, condominium_id, body.month))


@router.get("/units/{unit_id}/fee-payers")
def fee_payers(unit_id: uuid.UUID, user: CurrentUser, db: Db) -> FeePayersOut:
    return payers.get_payers(db, user, unit_id)


@router.put("/units/{unit_id}/fee-payers")
def set_fee_payers(unit_id: uuid.UUID, body: FeePayersIn, user: CurrentUser, db: Db) -> FeePayersOut:
    return payers.set_payers(db, user, unit_id, body)


@router.post("/units/{unit_id}/remind")
def remind(unit_id: uuid.UUID, user: CurrentUser, db: Db) -> RemindedOut:
    """„Напомни“ in the unpaid list: a notification to the unit's people, at most once a day."""
    return RemindedOut(reminded_at=reminders.remind(db, user, unit_id))


@router.post("/payments", status_code=201, dependencies=[Depends(sensitive_limit)])
def create_payment(body: PaymentIn, user: CurrentUser, db: Db, gateway: Pay) -> CheckoutOut:
    return payments.create_payment(db, user, gateway, body)


@router.get("/payments/{payment_id}")
def payment(payment_id: uuid.UUID, user: CurrentUser, db: Db, gateway: Pay) -> PaymentOut:
    return payments.check_payment(db, user, gateway, payment_id)


@router.post("/payments/stripe-webhook", status_code=204, include_in_schema=False)
async def stripe_webhook(
    request: Request, db: Db, gateway: Pay, stripe_signature: Annotated[str, Header()] = ""
) -> None:
    # async only to read the raw body: the signature is computed over the exact bytes Stripe sent.
    payments.handle_webhook(db, gateway, await request.body(), stripe_signature)
