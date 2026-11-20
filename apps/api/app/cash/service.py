"""The cash book (FIN09–FIN10): money received and paid out in cash, with proof.

The aim is not to prove who the manager is but to make any fraud visible:
- every cash payment gets the next receipt number, so a missing number shows;
- an expense has an invoice, or a reason and the craftsman's phone, and is visible to all owners;
- an expense without a document above the limit waits for the controller (AT14);
- the same invoice twice gives a warning (AT15);
- nothing is changed or deleted; a mistake is reversed with a reason (AT17).
"""

import base64
import binascii
import hashlib
import uuid
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import exists, func, or_, select, update
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings import access
from app.buildings.access import person_for
from app.buildings.models import (
    Condominium,
    Entrance,
    MemberRole,
    Membership,
    Ownership,
    Person,
    Unit,
)
from app.cash.models import (
    CashReceipt,
    Document,
    Expense,
    ExpenseDecision,
    ExpenseDispute,
    OpeningBalance,
    Reversal,
)
from app.cash.schemas import (
    MAX_FILE_BYTES,
    BookEntryOut,
    CashBookOut,
    CashUnitFinanceOut,
    CashUnitOut,
    ControllerCandidateOut,
    ControllerIn,
    ControllerOut,
    DisputeOut,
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
from app.db import utcnow
from app.errors import ApiError, ErrorCode
from app.finance.charges import require_not_disputed, this_month, units_of
from app.finance.labels import MONTH_NAMES, unit_label
from app.finance.models import (
    Charge,
    FeeCategory,
    JournalEntry,
    JournalKind,
    Payment,
    PaymentAllocation,
    PaymentStatus,
)
from app.finance.payments import confirm, paid_by_charge
from app.finance.reports import _unit_finance
from app.notifications import service as notifications
from app.notifications.service import Kind

SOFIA = ZoneInfo("Europe/Sofia")
# FIN10: an expense without a document above this needs the controller (100 € by default).
NO_DOCUMENT_LIMIT_CENTS = 10_000
# The first bytes of each allowed file type; the name and the declared type alone prove nothing.
SIGNATURES = {"image/jpeg": b"\xff\xd8\xff", "image/png": b"\x89PNG", "application/pdf": b"%PDF"}


# --- Documents ---------------------------------------------------------------------------------


def upload_document(db: DbSession, user: User, condominium_id: uuid.UUID, data: DocumentIn) -> DocumentOut:
    _require_manager(db, user, condominium_id)
    try:
        content = base64.b64decode(data.data, validate=True)
    except (binascii.Error, ValueError):
        raise _invalid("file", "Файлът не можа да се прочете") from None
    if len(content) > MAX_FILE_BYTES:
        raise _invalid("file", "Файлът е по-голям от 5 MB")
    if not content.startswith(SIGNATURES[data.content_type]):
        raise _invalid("file", "Приемаме само снимка (JPG, PNG) или PDF")
    document = Document(
        condominium_id=condominium_id,
        sha256=hashlib.sha256(content).hexdigest(),
        filename=data.filename,
        content_type=data.content_type,
        size=len(content),
        data=content,
        uploaded_by_id=user.id,
    )
    db.add(document)
    db.commit()
    return _document_out(document)


def get_document(db: DbSession, user: User, document_id: uuid.UUID) -> Document:
    document = db.get(Document, document_id)
    if document is None or not access.is_member(db, user, document.condominium_id):
        raise _not_found()
    return document


# --- Income -------------------------------------------------------------------------------------


def cash_units(db: DbSession, user: User, condominium_id: uuid.UUID) -> list[CashUnitOut]:
    """The apartments, for the "Обект" picker of a cash income (Figma 740:1431)."""
    _require_manager(db, user, condominium_id)
    return [_cash_unit(db, unit) for unit in units_of(db, condominium_id)]


def cash_unit_finance(
    db: DbSession, user: User, condominium_id: uuid.UUID, unit_id: uuid.UUID
) -> CashUnitFinanceOut:
    _require_manager(db, user, condominium_id)
    unit = _unit_in(db, condominium_id, unit_id)
    return CashUnitFinanceOut(unit=_cash_unit(db, unit), finance=_unit_finance(db, unit))


def record_income(db: DbSession, user: User, condominium_id: uuid.UUID, data: IncomeIn) -> ReceiptOut:
    """Cash for some charges of one apartment: the debt goes down, the cash box goes up (AT16)."""
    _require_manager(db, user, condominium_id)
    unit = _unit_in(db, condominium_id, data.unit_id)
    charges = db.scalars(
        select(Charge)
        .where(Charge.id.in_(data.charge_ids), Charge.unit_id == unit.id)
        .order_by(Charge.period)
    ).all()
    if len(charges) != len(set(data.charge_ids)):
        raise _invalid("chargeIds", "Непознато перо")
    paid = paid_by_charge(db, [c.id for c in charges])
    dues = {c.id: c.amount_cents - paid.get(c.id, 0) for c in charges}
    if any(due <= 0 for due in dues.values()):
        raise ApiError(
            409, ErrorCode.VALIDATION_FAILED, "Already paid", {"_": "Част от избраното вече е платено"}
        )

    # FOR UPDATE on the condominium: two receipts at the same moment wait for each other,
    # so each gets its own number and none is skipped.
    condominium = db.scalar(select(Condominium).where(Condominium.id == condominium_id).with_for_update())
    condominium.last_receipt_number += 1

    payment = Payment(
        unit_id=unit.id, amount_cents=sum(dues.values()), status=PaymentStatus.CREATED, provider="cash"
    )
    db.add(payment)
    db.flush()
    for charge in charges:
        db.add(PaymentAllocation(payment_id=payment.id, charge_id=charge.id, amount_cents=dues[charge.id]))
    db.flush()
    db.refresh(payment, ["allocations"])
    confirm(db, payment)
    payer = _cash_unit(db, unit)
    receipt = CashReceipt(
        condominium_id=condominium_id,
        number=condominium.last_receipt_number,
        payment_id=payment.id,
        unit_id=unit.id,
        payer_name=payer.payer_name,
        received_by_id=user.id,
        received_by_name=user.full_name,
    )
    db.add(receipt)
    db.flush()
    notifications.notify(
        db,
        notifications.unit_payer_ids(db, unit.id),
        notifications.building_of(db, condominium_id),
        Kind.CASH_RECEIPT,
        {
            "receiptId": str(receipt.id),
            "number": receipt.number,
            "amountCents": payment.amount_cents,
            "receivedBy": user.full_name,
        },
        skip=user.id,
    )
    db.commit()
    return _receipt_out(db, receipt)


def get_receipt(db: DbSession, user: User, receipt_id: uuid.UUID) -> ReceiptOut:
    """The manager and the controller see every receipt; an owner or resident sees their own."""
    receipt = db.get(CashReceipt, receipt_id)
    if receipt is None or not (
        access.is_manager(db, user, receipt.condominium_id)
        or access.is_controller(db, user, receipt.condominium_id)
        or access.can_pay(db, user, receipt.unit_id)
    ):
        raise _not_found()
    return _receipt_out(db, receipt)


def receipt_pdf(db: DbSession, user: User, receipt_id: uuid.UUID) -> tuple[bytes, str]:
    """The receipt as a PDF to keep, print or send; the same people may see it as the screen."""
    from app.meetings.documents import Line, local, long_date, to_pdf  # the shared PDF writer

    out = get_receipt(db, user, receipt_id)  # checks the rights
    condominium = db.get(Condominium, out.condominium_id)
    building = condominium.building
    moment = local(out.created_at.replace(tzinfo=None))
    number = f"№ {out.number:06d}"
    payer = out.payer_name or "не е въведен"
    lines = [
        Line(f"Разписка {number}", "title"),
        Line(f"{building.name} · {building.address}, {building.city}", "subtitle"),
        Line("Плащане в брой към етажната собственост", "subtitle"),
    ]
    if out.reversed:
        lines.append(Line("СТОРНИРАНА: тази разписка е отменена и не доказва плащане.", "heading"))
    lines += [
        Line("Обект", "heading"),
        Line(out.unit_label),
        Line("Платил", "heading"),
        Line(payer),
        Line("За", "heading"),
        Line(out.covers),
        Line("Сума", "heading"),
        Line(f"{_money(out.amount_cents)} в брой"),
        Line("Получил", "heading"),
        Line(f"{out.received_by}, {long_date(out.created_at.replace(tzinfo=None))}, {moment:%H:%M} ч."),
        Line(
            "Разписката доказва, че парите са предадени на етажната собственост. Тя не е фактура "
            "или касов бон. Номерата са поредни и без пропуски; същият запис е в касовата книга в HomEvolve.",
            "note",
        ),
    ]
    return to_pdf(lines, f"Разписка {number}"), f"razpiska-{out.number:06d}.pdf"


def _money(cents: int) -> str:
    """4835 → "48,35 €", as in the app; a real minus sign for a negative amount."""
    if cents < 0:
        return "−" + _money(-cents)
    whole, rest = divmod(cents, 100)
    return f"{whole:,}".replace(",", " ") + f",{rest:02d} €"


# --- Opening balance ----------------------------------------------------------------------------


def record_opening_balance(
    db: DbSession, user: User, condominium_id: uuid.UUID, data: OpeningBalanceIn
) -> OpeningBalanceOut:
    """The cash already in the box when the building starts with the app. Entered once; a wrong one
    is reversed and entered again, so the book shows both."""
    _require_manager(db, user, condominium_id)
    if data.as_of > datetime.now(SOFIA).date():
        raise _invalid("asOf", "Датата не може да е в бъдещето")
    # FOR UPDATE on the condominium: two managers at the same moment cannot both enter one.
    db.scalar(select(Condominium).where(Condominium.id == condominium_id).with_for_update())
    if _opening_balance(db, condominium_id) is not None:
        raise ApiError(
            409,
            ErrorCode.VALIDATION_FAILED,
            "Opening balance already entered",
            {"_": "Началната наличност вече е въведена. Сторнирай я, ако е грешна."},
        )
    opening = OpeningBalance(
        condominium_id=condominium_id,
        amount_cents=data.amount_cents,
        as_of=data.as_of,
        fund=data.fund,
        note=_blank(data.note),
        created_by_id=user.id,
        created_by_name=user.full_name,
    )
    db.add(opening)
    db.commit()
    return _opening_out(db, user, opening)


def get_opening_balance(db: DbSession, user: User, opening_id: uuid.UUID) -> OpeningBalanceOut:
    """The manager and the controller see it, like the rest of the book."""
    opening = db.get(OpeningBalance, opening_id)
    if opening is None or not (
        access.is_manager(db, user, opening.condominium_id)
        or access.is_controller(db, user, opening.condominium_id)
    ):
        raise _not_found()
    return _opening_out(db, user, opening)


def opening_by_fund(db: DbSession, condominium_id: uuid.UUID) -> dict[str, int]:
    """The opening balance that counts, by fund (MAINTENANCE or REPAIR); empty without one."""
    opening = _opening_balance(db, condominium_id)
    return {opening.fund: opening.amount_cents} if opening else {}


# --- Expenses -----------------------------------------------------------------------------------


def record_expense(db: DbSession, user: User, condominium_id: uuid.UUID, data: ExpenseIn) -> ExpenseOut:
    _require_manager(db, user, condominium_id)
    if data.no_document:
        if not (data.no_document_reason or "").strip():
            raise _invalid("noDocumentReason", "Напиши защо няма документ")
        if not (data.craftsman_phone or "").strip():
            raise _invalid("craftsmanPhone", "Въведи телефона на майстора")
        document = None
    else:
        # With an invoice the supplier is the company on it: the first thing owners see in the book.
        if len((data.supplier or "").strip()) < 2:
            raise _invalid("supplier", "Въведи доставчика")
        document = db.get(Document, data.document_id) if data.document_id else None
        if document is None or document.condominium_id != condominium_id:
            raise _invalid("documentId", "Качи фактурата или бележката")
    if data.category == FeeCategory.REPAIR_FUND and not (data.assembly_decision or "").strip():
        raise _invalid("assemblyDecision", "Разход от фонда иска решение на общото събрание")
    if not data.confirm_duplicate:
        _warn_if_duplicate(db, condominium_id, data, document)
    if not data.confirm_low_cash:
        _warn_if_low_cash(db, condominium_id, data.amount_cents)

    expense = Expense(
        condominium_id=condominium_id,
        amount_cents=data.amount_cents,
        spent_on=data.spent_on,
        category=data.category,
        supplier=_blank(data.supplier),
        eik=_blank(data.eik),
        document_no=None if data.no_document else _blank(data.document_no),
        document_id=document.id if document else None,
        description=data.description.strip(),
        no_document=data.no_document,
        no_document_reason=_blank(data.no_document_reason) if data.no_document else None,
        craftsman_phone=_blank(data.craftsman_phone) if data.no_document else None,
        needs_controller=data.no_document and data.amount_cents > NO_DOCUMENT_LIMIT_CENTS,
        assembly_decision=_blank(data.assembly_decision),
        created_by_id=user.id,
        created_by_name=user.full_name,
    )
    db.add(expense)
    db.commit()
    return _expense_out(db, user, expense)


def get_expense(db: DbSession, user: User, expense_id: uuid.UUID) -> ExpenseOut:
    expense = db.get(Expense, expense_id)
    if expense is None or not access.is_member(db, user, expense.condominium_id):
        raise _not_found()
    return _expense_out(db, user, expense)


def dispute_expense(db: DbSession, user: User, expense_id: uuid.UUID, text: str) -> ExpenseOut:
    """Any owner may say an expense is wrong; the manager and everyone else see it."""
    expense = db.get(Expense, expense_id)
    if expense is None or not access.is_member(db, user, expense.condominium_id):
        raise _not_found()
    if not access.owns_in(db, user, expense.condominium_id):
        raise ApiError(403, ErrorCode.FORBIDDEN, "Only owners can dispute")
    db.add(
        ExpenseDispute(expense_id=expense.id, user_id=user.id, author_name=user.full_name, text=text.strip())
    )
    db.commit()
    return _expense_out(db, user, expense)


def decide_expense(db: DbSession, user: User, expense_id: uuid.UUID, approve: bool) -> ExpenseOut:
    expense = db.get(Expense, expense_id)
    if expense is None or not access.is_member(db, user, expense.condominium_id):
        raise _not_found()
    if not _can_decide(db, user, expense):
        raise ApiError(403, ErrorCode.FORBIDDEN, "Only the controller decides, and not on their own expense")
    db.add(
        ExpenseDecision(
            expense_id=expense.id, approved=approve, decided_by_id=user.id, decided_by_name=user.full_name
        )
    )
    db.commit()
    return _expense_out(db, user, expense)


def reverse(db: DbSession, user: User, data: ReversalIn) -> None:
    """Cancels a receipt, an expense or the opening balance, with a reason. The original row stays;
    a new one cancels it.

    Only the manager reverses.
    """
    targets = [
        (CashReceipt, Reversal.receipt_id, data.receipt_id),
        (Expense, Reversal.expense_id, data.expense_id),
        (OpeningBalance, Reversal.opening_balance_id, data.opening_balance_id),
    ]
    chosen = [(model, column, value) for model, column, value in targets if value is not None]
    if len(chosen) != 1:
        raise _invalid("_", "Избери какво да се сторнира")
    model, column, target_id = chosen[0]
    target = db.get(model, target_id)
    if target is None:
        raise _not_found()
    _require_manager(db, user, target.condominium_id)
    taken = select(Reversal.id).where(column == target_id)
    if db.scalar(taken):
        raise ApiError(
            409, ErrorCode.VALIDATION_FAILED, "Already reversed", {"_": "Записът вече е сторниран"}
        )

    db.add(
        Reversal(
            condominium_id=target.condominium_id,
            receipt_id=data.receipt_id,
            expense_id=data.expense_id,
            opening_balance_id=data.opening_balance_id,
            reason=data.reason.strip(),
            created_by_id=user.id,
            created_by_name=user.full_name,
        )
    )
    if isinstance(target, CashReceipt):
        # The charges this cash paid are owed again; the journal records why.
        for allocation in target.payment.allocations:
            db.add(
                JournalEntry(
                    condominium_id=target.condominium_id,
                    unit_id=target.unit_id,
                    kind=JournalKind.REVERSAL,
                    category=allocation.charge.category,
                    amount_cents=allocation.amount_cents,
                    charge_id=allocation.charge_id,
                    payment_id=target.payment_id,
                )
            )
    db.commit()


# --- Book, lists and the controller --------------------------------------------------------------


def cash_book(db: DbSession, user: User, building_id: uuid.UUID, condominium_id: uuid.UUID) -> CashBookOut:
    """The full book, for the manager and the controller only: incomes name apartments (REG04)."""
    condominium = _condominium_in(db, building_id, condominium_id)
    manager = access.is_manager(db, user, condominium.id)
    if not (manager or access.is_controller(db, user, condominium.id)):
        raise _not_found()

    receipts = db.scalars(select(CashReceipt).where(CashReceipt.condominium_id == condominium.id)).all()
    expenses = db.scalars(select(Expense).where(Expense.condominium_id == condominium.id)).all()
    openings = db.scalars(select(OpeningBalance).where(OpeningBalance.condominium_id == condominium.id)).all()
    reversals = db.scalars(select(Reversal).where(Reversal.condominium_id == condominium.id)).all()
    reversed_receipts = {r.receipt_id for r in reversals if r.receipt_id}
    reversed_expenses = {r.expense_id for r in reversals if r.expense_id}
    reversed_openings = {r.opening_balance_id for r in reversals if r.opening_balance_id}
    receipt_by_id = {r.id: r for r in receipts}
    expense_by_id = {e.id: e for e in expenses}
    opening_by_id = {o.id: o for o in openings}

    entries: list[BookEntryOut] = []
    for o in openings:
        entries.append(
            BookEntryOut(
                kind="OPENING",
                id=o.id,
                target_id=None,
                title="Начална наличност",
                detail=" · ".join(filter(None, [o.note, _short(o.created_by_name)])),
                amount_cents=o.amount_cents,
                # The day the cash was counted, so it stands where it belongs in time.
                created_at=datetime.combine(o.as_of, datetime.min.time(), UTC),
                no_document=False,
                status=None,
                reversed=o.id in reversed_openings,
            )
        )
    for r in receipts:
        entries.append(
            BookEntryOut(
                kind="INCOME",
                id=r.id,
                target_id=None,
                title=unit_label(r.unit, r.unit.entrance),
                detail=f"Разписка № {r.number:06d} · {_short(r.received_by_name)}",
                amount_cents=r.payment.amount_cents,
                created_at=_utc(r.created_at),
                no_document=False,
                status=None,
                reversed=r.id in reversed_receipts,
            )
        )
    statuses = _statuses(db, [e.id for e in expenses])
    for e in expenses:
        detail = "Без документ" if e.no_document else f"Документ {e.document_no or e.document.filename}"
        entries.append(
            BookEntryOut(
                kind="EXPENSE",
                id=e.id,
                target_id=None,
                title=e.supplier or e.description,
                detail=f"{detail} · {_short(e.created_by_name)}",
                amount_cents=-e.amount_cents,
                created_at=_utc(e.created_at),
                no_document=e.no_document,
                status=statuses[e.id],
                reversed=e.id in reversed_expenses,
            )
        )
    for rev in reversals:
        if rev.receipt_id:
            original = receipt_by_id[rev.receipt_id]
            label, amount = f"№ {original.number:06d}", -original.payment.amount_cents
        elif rev.opening_balance_id:
            label, amount = "началната наличност", -opening_by_id[rev.opening_balance_id].amount_cents
        else:
            original = expense_by_id[rev.expense_id]
            label, amount = original.supplier or original.description, original.amount_cents
        entries.append(
            BookEntryOut(
                kind="REVERSAL",
                id=rev.id,
                target_id=rev.receipt_id or rev.expense_id or rev.opening_balance_id,
                title=f"Сторно на {label}",
                detail=f"{rev.reason} · {_short(rev.created_by_name)}",
                amount_cents=amount,
                created_at=_utc(rev.created_at),
                no_document=False,
                status=None,
                reversed=False,
            )
        )
    entries.sort(key=lambda entry: entry.created_at, reverse=True)
    month = this_month()
    opening = _opening_balance(db, condominium.id)
    return CashBookOut(
        condominium_id=condominium.id,
        balance_cents=sum(entry.amount_cents for entry in entries),
        opening_balance=_opening_out(db, user, opening) if opening else None,
        undocumented_this_month_cents=sum(
            e.amount_cents
            for e in expenses
            if e.no_document and e.id not in reversed_expenses and e.spent_on >= month
        ),
        entries=entries,
        next_receipt_number=condominium.last_receipt_number + 1,
        can_record=manager,
    )


def cash_balance(db: DbSession, condominium_id: uuid.UUID) -> int:
    """The opening balance plus cash received minus cash spent, without reversed records."""
    income = db.scalar(
        select(func.coalesce(func.sum(Payment.amount_cents), 0))
        .join(CashReceipt, CashReceipt.payment_id == Payment.id)
        .where(
            CashReceipt.condominium_id == condominium_id, ~_reversed(Reversal.receipt_id == CashReceipt.id)
        )
    )
    spent = db.scalar(
        select(func.coalesce(func.sum(Expense.amount_cents), 0)).where(
            Expense.condominium_id == condominium_id, ~_reversed(Reversal.expense_id == Expense.id)
        )
    )
    return sum(opening_by_fund(db, condominium_id).values()) + int(income) - int(spent)


def expenses_of(db: DbSession, condominium_id: uuid.UUID, month=None) -> list[Expense]:
    """Expenses that count (not reversed), optionally of one month."""
    query = select(Expense).where(
        Expense.condominium_id == condominium_id, ~_reversed(Reversal.expense_id == Expense.id)
    )
    if month is not None:
        next_month = month.replace(year=month.year + month.month // 12, month=month.month % 12 + 1)
        query = query.where(Expense.spent_on >= month, Expense.spent_on < next_month)
    return list(db.scalars(query.order_by(Expense.spent_on.desc())))


def expense_rows(
    db: DbSession, user: User, building_id: uuid.UUID, condominium_id: uuid.UUID, month
) -> list[ExpenseRowOut]:
    """The month's expenses for every member of the building (FIN10: visible to all owners)."""
    condominium = _condominium_in(db, building_id, condominium_id)
    if not access.is_member(db, user, condominium.id):
        raise _not_found()
    expenses = db.scalars(
        select(Expense)
        .where(Expense.condominium_id == condominium.id)
        .where(Expense.spent_on >= month)
        .where(
            Expense.spent_on < month.replace(year=month.year + month.month // 12, month=month.month % 12 + 1)
        )
        .order_by(Expense.spent_on.desc())
    ).all()
    return _rows(db, expenses)


def awaiting_controller(db: DbSession, user: User, building_id: uuid.UUID) -> list[ExpenseRowOut]:
    """Expenses waiting for me as the controller of a condominium in this building."""
    condominiums = db.scalars(select(Condominium).where(Condominium.building_id == building_id)).all()
    mine = [c.id for c in condominiums if access.is_controller(db, user, c.id)]
    if not mine:
        return []
    expenses = db.scalars(
        select(Expense)
        .where(
            Expense.condominium_id.in_(mine),
            Expense.needs_controller.is_(True),
            ~exists().where(ExpenseDecision.expense_id == Expense.id),
            ~_reversed(Reversal.expense_id == Expense.id),
            or_(Expense.created_by_id.is_(None), Expense.created_by_id != user.id),
        )
        .order_by(Expense.created_at)
    ).all()
    return _rows(db, expenses)


def controller(db: DbSession, user: User, condominium_id: uuid.UUID) -> ControllerOut:
    """Registered owners who can be the controller, and the current one."""
    _require_manager(db, user, condominium_id, allow_disputed=True)
    owners = db.execute(
        select(Person, Unit, Entrance)
        .join(Ownership, Ownership.person_id == Person.id)
        .join(Unit, Unit.id == Ownership.unit_id)
        .join(Entrance, Entrance.id == Unit.entrance_id)
        .where(
            Entrance.condominium_id == condominium_id,
            Ownership.ended_at.is_(None),
            Person.user_id.is_not(None),
        )
        .order_by(Person.full_name, Entrance.sort_order, Unit.sort_order)
    ).all()
    units: dict[uuid.UUID, list[str]] = {}
    people: dict[uuid.UUID, Person] = {}
    for person, unit, entrance in owners:
        people[person.id] = person
        units.setdefault(person.id, []).append(unit_label(unit, entrance))
    me = person_for(db, user)
    candidates = [
        ControllerCandidateOut(person_id=p.id, name=p.full_name, units=", ".join(units[p.id]))
        for p in people.values()
        if p.id != me.id  # the manager cannot check themselves
    ]
    current_id = db.scalar(
        select(Membership.person_id).where(
            Membership.condominium_id == condominium_id,
            Membership.role == MemberRole.CONTROLLER,
            Membership.ended_at.is_(None),
        )
    )
    current = next((c for c in candidates if c.person_id == current_id), None)
    return ControllerOut(current=current, candidates=candidates)


def set_controller(db: DbSession, user: User, condominium_id: uuid.UUID, data: ControllerIn) -> ControllerOut:
    choices = controller(db, user, condominium_id)
    if data.person_id is not None and data.person_id not in {c.person_id for c in choices.candidates}:
        raise _invalid("personId", "Контрольорът трябва да е регистриран собственик в сградата")
    # The old controller's role ends (history stays); the new one starts now.
    db.execute(
        update(Membership)
        .where(
            Membership.condominium_id == condominium_id,
            Membership.role == MemberRole.CONTROLLER,
            Membership.ended_at.is_(None),
        )
        .values(ended_at=utcnow())
    )
    if data.person_id is not None:
        db.add(
            Membership(condominium_id=condominium_id, person_id=data.person_id, role=MemberRole.CONTROLLER)
        )
    db.commit()
    return controller(db, user, condominium_id)


# --- Helpers ------------------------------------------------------------------------------------


def _warn_if_duplicate(
    db: DbSession, condominium_id: uuid.UUID, data: ExpenseIn, document: Document | None
) -> None:
    """AT15: the same file, or the same invoice number from the same supplier, already in the book."""
    same_file = document is not None and db.scalar(
        select(
            exists().where(
                Expense.condominium_id == condominium_id,
                Expense.document_id == Document.id,
                Document.sha256 == document.sha256,
            )
        )
    )
    same_number = bool(
        data.document_no
        and data.eik
        and db.scalar(
            select(
                exists().where(
                    Expense.condominium_id == condominium_id,
                    Expense.document_no == data.document_no.strip(),
                    Expense.eik == data.eik.strip(),
                )
            )
        )
    )
    if same_file or same_number:
        message = (
            "Този файл вече е качен към друг разход."
            if same_file
            else "Фактура с този номер от този доставчик вече е записана."
        )
        raise ApiError(409, ErrorCode.DUPLICATE_DOCUMENT, "Possible duplicate", {"_": message})


def _warn_if_low_cash(db: DbSession, condominium_id: uuid.UUID, amount_cents: int) -> None:
    """Cash cannot be paid out of an empty box; the manager may still go ahead, knowingly
    (for example money advanced from their own pocket). The opening balance counts."""
    balance = cash_balance(db, condominium_id)
    if amount_cents > balance:
        message = (
            f"В касата има {_money(balance)}, а разходът е {_money(amount_cents)}. "
            f"След него наличността ще е {_money(balance - amount_cents)}."
        )
        raise ApiError(409, ErrorCode.LOW_CASH, "Not enough cash", {"_": message})


def _statuses(db: DbSession, expense_ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    decisions = {
        d.expense_id: d
        for d in db.scalars(select(ExpenseDecision).where(ExpenseDecision.expense_id.in_(expense_ids)))
    }
    result = {}
    for expense in db.scalars(select(Expense).where(Expense.id.in_(expense_ids))):
        decision = decisions.get(expense.id)
        if not expense.needs_controller:
            result[expense.id] = "RECORDED"
        elif decision is None:
            result[expense.id] = "AWAITING_CONTROLLER"
        else:
            result[expense.id] = "APPROVED" if decision.approved else "REJECTED"
    return result


def _rows(db: DbSession, expenses) -> list[ExpenseRowOut]:
    ids = [e.id for e in expenses]
    statuses = _statuses(db, ids)
    disputed = set(db.scalars(select(ExpenseDispute.expense_id).where(ExpenseDispute.expense_id.in_(ids))))
    reversed_ids = set(db.scalars(select(Reversal.expense_id).where(Reversal.expense_id.in_(ids))))
    return [
        ExpenseRowOut(
            id=e.id,
            supplier=e.supplier,
            description=e.description,
            category=e.category,
            amount_cents=e.amount_cents,
            spent_on=e.spent_on,
            no_document=e.no_document,
            status=statuses[e.id],
            disputed=e.id in disputed,
            reversed=e.id in reversed_ids,
        )
        for e in expenses
    ]


def _expense_out(db: DbSession, user: User, expense: Expense) -> ExpenseOut:
    status = _statuses(db, [expense.id])[expense.id]
    decision = db.scalar(select(ExpenseDecision).where(ExpenseDecision.expense_id == expense.id))
    reversal = db.scalar(select(Reversal).where(Reversal.expense_id == expense.id))
    disputes = db.scalars(
        select(ExpenseDispute)
        .where(ExpenseDispute.expense_id == expense.id)
        .order_by(ExpenseDispute.created_at)
    ).all()
    condominium = db.get(Condominium, expense.condominium_id)
    return ExpenseOut(
        id=expense.id,
        condominium_id=expense.condominium_id,
        building_id=condominium.building_id,
        amount_cents=expense.amount_cents,
        spent_on=expense.spent_on,
        category=expense.category,
        supplier=expense.supplier,
        eik=expense.eik,
        document_no=expense.document_no,
        document=_document_out(expense.document) if expense.document else None,
        description=expense.description,
        no_document=expense.no_document,
        no_document_reason=expense.no_document_reason,
        craftsman_phone=expense.craftsman_phone,
        assembly_decision=expense.assembly_decision,
        created_by=expense.created_by_name,
        created_at=_utc(expense.created_at),
        status=status,
        decided_by=decision.decided_by_name if decision else None,
        disputes=[
            DisputeOut(author=d.author_name, text=d.text, created_at=_utc(d.created_at)) for d in disputes
        ],
        reversed_reason=reversal.reason if reversal else None,
        can_dispute=reversal is None and access.owns_in(db, user, expense.condominium_id),
        can_decide=reversal is None and _can_decide(db, user, expense),
        can_reverse=reversal is None and access.is_manager(db, user, expense.condominium_id),
    )


def _can_decide(db: DbSession, user: User, expense: Expense) -> bool:
    return (
        expense.needs_controller
        and expense.created_by_id != user.id  # nobody checks their own expense
        and access.is_controller(db, user, expense.condominium_id)
        and not db.scalar(select(exists().where(ExpenseDecision.expense_id == expense.id)))
    )


def _receipt_out(db: DbSession, receipt: CashReceipt) -> ReceiptOut:
    months: dict = {}
    for allocation in receipt.payment.allocations:
        months.setdefault(allocation.charge.period, []).append(allocation.charge)
    covers = ", ".join(
        f"{MONTH_NAMES[m.month - 1]} {m.year} ({len(items)} {'перо' if len(items) == 1 else 'пера'})"
        for m, items in sorted(months.items(), reverse=True)
    )
    condominium = db.get(Condominium, receipt.condominium_id)
    unit = receipt.unit
    return ReceiptOut(
        id=receipt.id,
        number=receipt.number,
        unit_label=unit_label(unit, unit.entrance),
        payer_name=receipt.payer_name,
        registered=_cash_unit(db, unit).registered,
        covers=covers,
        amount_cents=receipt.payment.amount_cents,
        received_by=receipt.received_by_name,
        created_at=_utc(receipt.created_at),
        reversed=bool(db.scalar(select(exists().where(Reversal.receipt_id == receipt.id)))),
        building_id=condominium.building_id,
        condominium_id=condominium.id,
    )


def _cash_unit(db: DbSession, unit: Unit) -> CashUnitOut:
    owners = db.scalars(
        select(Person)
        .join(Ownership, Ownership.person_id == Person.id)
        .where(Ownership.unit_id == unit.id, Ownership.ended_at.is_(None))
        .order_by(Person.full_name)
    ).all()
    return CashUnitOut(
        unit_id=unit.id,
        unit_label=unit_label(unit, unit.entrance),
        payer_name=", ".join(p.full_name for p in owners),
        registered=any(p.user_id for p in owners),
    )


def _unit_in(db: DbSession, condominium_id: uuid.UUID, unit_id: uuid.UUID) -> Unit:
    unit = db.get(Unit, unit_id)
    if unit is None or unit.entrance.condominium_id != condominium_id:
        raise _not_found()
    return unit


def _condominium_in(db: DbSession, building_id: uuid.UUID, condominium_id: uuid.UUID) -> Condominium:
    condominium = db.get(Condominium, condominium_id)
    if condominium is None or condominium.building_id != building_id:
        raise _not_found()
    return condominium


def _require_manager(
    db: DbSession, user: User, condominium_id: uuid.UUID, allow_disputed: bool = False
) -> None:
    if not access.is_manager(db, user, condominium_id):
        raise _not_found()
    if not allow_disputed:
        require_not_disputed(db, condominium_id)


def _reversed(condition):
    return exists().where(condition)


def _opening_balance(db: DbSession, condominium_id: uuid.UUID) -> OpeningBalance | None:
    """The opening balance that counts: the one not reversed (at most one)."""
    return db.scalar(
        select(OpeningBalance).where(
            OpeningBalance.condominium_id == condominium_id,
            ~_reversed(Reversal.opening_balance_id == OpeningBalance.id),
        )
    )


def _opening_out(db: DbSession, user: User, opening: OpeningBalance) -> OpeningBalanceOut:
    reversal = db.scalar(select(Reversal).where(Reversal.opening_balance_id == opening.id))
    return OpeningBalanceOut(
        id=opening.id,
        condominium_id=opening.condominium_id,
        amount_cents=opening.amount_cents,
        as_of=opening.as_of,
        fund=opening.fund,
        note=opening.note,
        created_by=opening.created_by_name,
        created_at=_utc(opening.created_at),
        reversed_reason=reversal.reason if reversal else None,
        can_reverse=reversal is None and access.is_manager(db, user, opening.condominium_id),
    )


def _document_out(document: Document) -> DocumentOut:
    return DocumentOut(
        id=document.id,
        filename=document.filename,
        content_type=document.content_type,
        size=document.size,
        created_at=_utc(document.created_at),
    )


def _short(name: str) -> str:
    """ "Мария Иванова" → "Мария И." as in the book (Figma 740:1511)."""
    parts = name.split()
    return f"{parts[0]} {parts[-1][0]}." if len(parts) > 1 else name


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC)


def _blank(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


def _invalid(field: str, message: str) -> ApiError:
    return ApiError(400, ErrorCode.VALIDATION_FAILED, "Invalid cash record", {field: message})


def _not_found() -> ApiError:
    return ApiError(404, ErrorCode.NOT_FOUND, "Not found")
