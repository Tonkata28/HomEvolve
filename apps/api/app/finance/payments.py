"""Payments through Stripe Checkout (FIN04).

How a payment goes:
1. The app sends which charges to pay. We save a payment with status CREATED and ask Stripe
   for a Checkout page (Stripe's own payment form: card, Google Pay, Apple Pay).
2. The person pays on Stripe's page. Card numbers never reach our server.
3. Stripe tells us it is paid in two ways: a signed webhook call to our server, and our own check
   when the app comes back from the page. Whichever arrives first confirms the payment;
   the second finds it already confirmed and does nothing (AT05).
"""

import logging
import uuid
from dataclasses import dataclass
from typing import Literal

import stripe
from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings import access
from app.buildings.models import Entrance, Unit
from app.config import get_settings
from app.db import utcnow
from app.errors import ApiError, ErrorCode
from app.finance.charges import require_not_disputed
from app.finance.labels import charge_line, unit_label
from app.finance.models import (
    Charge,
    JournalEntry,
    JournalKind,
    Payment,
    PaymentAllocation,
    PaymentStatus,
)
from app.finance.schemas import CheckoutOut, PaymentIn, PaymentOut

logger = logging.getLogger("homevolve.payments")

Outcome = Literal["paid", "failed", "pending"]


@dataclass
class Checkout:
    ref: str  # the provider's id of the payment page
    url: str  # where the app sends the person to pay


class StripeGateway:
    """The real provider. With test keys (sk_test_…) it accepts only test cards."""

    name = "stripe"

    def __init__(self, secret_key: str, webhook_secret: str) -> None:
        self._client = stripe.StripeClient(secret_key)
        self._webhook_secret = webhook_secret

    def create_checkout(
        self, payment_id: uuid.UUID, lines: list[tuple[str, int]], success_url: str, cancel_url: str
    ) -> Checkout:
        session = self._client.v1.checkout.sessions.create(
            params={
                "mode": "payment",
                "locale": "bg",
                "line_items": [
                    {
                        "quantity": 1,
                        "price_data": {
                            "currency": "eur",
                            "unit_amount": amount,
                            "product_data": {"name": name},
                        },
                    }
                    for name, amount in lines
                ],
                "success_url": success_url,
                "cancel_url": cancel_url,
                "client_reference_id": str(payment_id),
                "metadata": {"payment_id": str(payment_id)},
            },
            # If the request is repeated (e.g. a network retry), Stripe returns the same page.
            options={"idempotency_key": f"checkout-{payment_id}"},
        )
        return Checkout(ref=session.id, url=session.url or "")

    def outcome(self, ref: str) -> Outcome:
        session = self._client.v1.checkout.sessions.retrieve(ref)
        if session.payment_status in ("paid", "no_payment_required"):
            return "paid"
        return "failed" if session.status == "expired" else "pending"

    def webhook(self, payload: bytes, signature: str) -> tuple[str, Outcome] | None:
        """Checks Stripe's signature and returns (page id, outcome), or None for other events."""
        event = self._client.construct_event(payload, signature, self._webhook_secret)
        if event.type in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
            session = event.data.object
            return (session["id"], "paid") if session["payment_status"] == "paid" else None
        if event.type in ("checkout.session.expired", "checkout.session.async_payment_failed"):
            return event.data.object["id"], "failed"
        return None


class FakeGateway:
    """Stand-in for tests and for local development without Stripe keys. Never used in production.

    The "payment page" is our own return address, and every payment counts as paid.
    """

    name = "fake"
    result: Outcome = "paid"  # tests switch this to check the other outcomes

    def create_checkout(
        self, payment_id: uuid.UUID, lines: list[tuple[str, int]], success_url: str, cancel_url: str
    ) -> Checkout:
        return Checkout(ref=f"fake_{payment_id}", url=success_url)

    def outcome(self, ref: str) -> Outcome:
        return self.result

    def webhook(self, payload: bytes, signature: str) -> tuple[str, Outcome] | None:
        return None


Gateway = StripeGateway | FakeGateway
_fake = FakeGateway()


def get_gateway() -> Gateway:
    """FastAPI dependency: Stripe when a key is configured, the stand-in otherwise (never in production)."""
    settings = get_settings()
    if settings.stripe_secret_key:
        return StripeGateway(settings.stripe_secret_key, settings.stripe_webhook_secret)
    if settings.app_env == "production":
        raise ApiError(503, ErrorCode.INTERNAL, "Payments are not configured")
    return _fake


def create_payment(db: DbSession, user: User, gateway: Gateway, data: PaymentIn) -> CheckoutOut:
    unit = db.get(Unit, data.unit_id)
    if unit is None or not access.can_pay(db, user, unit.id):
        raise ApiError(404, ErrorCode.NOT_FOUND, "Unit not found")
    entrance = db.get(Entrance, unit.entrance_id)
    require_not_disputed(db, entrance.condominium_id)

    charges = db.scalars(
        select(Charge)
        .where(Charge.id.in_(data.charge_ids), Charge.unit_id == unit.id)
        .order_by(Charge.period)
    ).all()
    if len(charges) != len(set(data.charge_ids)):
        raise ApiError(400, ErrorCode.VALIDATION_FAILED, "Unknown charge")
    paid = paid_by_charge(db, [c.id for c in charges])
    dues = {c.id: c.amount_cents - paid.get(c.id, 0) for c in charges}
    if any(due <= 0 for due in dues.values()):
        raise ApiError(
            409, ErrorCode.VALIDATION_FAILED, "Already paid", {"_": "Част от избраното вече е платено"}
        )

    payment = Payment(
        unit_id=unit.id,
        user_id=user.id,
        amount_cents=sum(dues.values()),
        status=PaymentStatus.CREATED,
        provider=gateway.name,
    )
    db.add(payment)
    db.flush()  # the payment id goes into the return address and to Stripe
    for charge in charges:
        db.add(PaymentAllocation(payment_id=payment.id, charge_id=charge.id, amount_cents=dues[charge.id]))

    origin = _return_origin(data.return_origin)
    label = unit_label(unit, entrance)
    try:
        checkout = gateway.create_checkout(
            payment.id,
            [(charge_line(c, label), dues[c.id]) for c in charges],
            success_url=f"{origin}/payments/{payment.id}",
            cancel_url=f"{origin}/payments/{payment.id}?cancelled=1",
        )
    except stripe.StripeError as error:
        db.rollback()
        logger.error("Stripe refused the checkout: %s", error)
        raise ApiError(503, ErrorCode.INTERNAL, "The payment provider is not available") from None
    payment.provider_ref = checkout.ref
    db.commit()
    return CheckoutOut(payment_id=payment.id, checkout_url=checkout.url)


def check_payment(db: DbSession, user: User, gateway: Gateway, payment_id: uuid.UUID) -> PaymentOut:
    """The app asks after coming back from the payment page. Also asks Stripe if still unknown."""
    payment = db.get(Payment, payment_id)
    if payment is None or payment.user_id != user.id:
        raise ApiError(404, ErrorCode.NOT_FOUND, "Payment not found")
    if payment.status == PaymentStatus.CREATED and payment.provider_ref and payment.provider == gateway.name:
        try:
            settle(db, payment.provider_ref, gateway.outcome(payment.provider_ref))
        except stripe.StripeError as error:
            logger.warning("Could not ask Stripe about %s: %s", payment.provider_ref, error)
        db.refresh(payment)
    unit = db.get(Unit, payment.unit_id)
    entrance = db.get(Entrance, unit.entrance_id)
    return PaymentOut(
        id=payment.id,
        status=payment.status,
        amount_cents=payment.amount_cents,
        unit_id=payment.unit_id,
        building_id=entrance.building_id,
        confirmed_at=payment.confirmed_at,
    )


def handle_webhook(db: DbSession, gateway: Gateway, payload: bytes, signature: str) -> None:
    try:
        event = gateway.webhook(payload, signature)
    except (ValueError, stripe.SignatureVerificationError):
        # Not signed by Stripe with our secret: someone else is calling.
        raise ApiError(400, ErrorCode.VALIDATION_FAILED, "Invalid signature") from None
    if event is not None:
        settle(db, *event)


def settle(db: DbSession, ref: str, outcome: Outcome) -> None:
    """Records what the provider said. Safe to call any number of times for the same payment."""
    if outcome == "pending":
        return
    # FOR UPDATE: a webhook and the app's check may arrive at the same moment; one waits for the other.
    payment = db.scalar(select(Payment).where(Payment.provider_ref == ref).with_for_update())
    if payment is None or payment.status != PaymentStatus.CREATED:
        db.rollback()
        return
    if outcome == "failed":
        payment.status = PaymentStatus.FAILED
    else:
        confirm(db, payment)
        if payment.user_id:
            from app.notifications import service as notifications  # imports finance models itself

            unit = db.get(Unit, payment.unit_id)
            notifications.notify(
                db,
                [payment.user_id],
                unit.entrance.building_id,
                notifications.Kind.PAYMENT,
                {"amountCents": payment.amount_cents},
            )
    db.commit()


def confirm(db: DbSession, payment: Payment) -> None:
    """Marks a payment confirmed and writes each covered charge into the journal. Does not commit."""
    payment.status = PaymentStatus.CONFIRMED
    payment.confirmed_at = utcnow()
    for allocation in payment.allocations:
        charge = allocation.charge
        db.add(
            JournalEntry(
                condominium_id=charge.condominium_id,
                unit_id=payment.unit_id,
                kind=JournalKind.PAYMENT,
                category=charge.category,
                amount_cents=allocation.amount_cents,
                charge_id=charge.id,
                payment_id=payment.id,
            )
        )


def paid_by_charge(db: DbSession, charge_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    """How much of each charge is covered by confirmed payments."""
    if not charge_ids:
        return {}
    rows = db.execute(
        select(PaymentAllocation.charge_id, func.sum(PaymentAllocation.amount_cents))
        .join(Payment, Payment.id == PaymentAllocation.payment_id)
        .where(PaymentAllocation.charge_id.in_(charge_ids), counted())
        .group_by(PaymentAllocation.charge_id)
    ).all()
    return {charge_id: int(total) for charge_id, total in rows}


def counted():
    """Condition for payments that count: confirmed, and not a cash receipt that was reversed."""
    from app.cash.models import CashReceipt, Reversal  # the cash module builds on this one

    reversed_receipt = exists().where(
        CashReceipt.payment_id == Payment.id, Reversal.receipt_id == CashReceipt.id
    )
    return (Payment.status == PaymentStatus.CONFIRMED) & ~reversed_receipt


def _return_origin(requested: str | None) -> str:
    """Only our own site or app may be the return address, so the page cannot send people elsewhere."""
    settings = get_settings()
    allowed = {settings.app_web_url.rstrip("/"), *settings.cors_origin_list}
    origin = (requested or "").rstrip("/")
    return origin if origin in allowed else settings.app_web_url.rstrip("/")
