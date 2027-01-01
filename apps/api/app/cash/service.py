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
    PaidFrom,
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
        raise _invalid("chargeIds", "Непозната категория")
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
        document = db.get(Document, data.document_id) if data.document_id else None
        if document is None or document.condominium_id != condominium_id:
            raise _invalid("documentId", "Качи фактурата или бележката")
    if data.category == FeeCategory.REPAIR_FUND and not (data.assembly_decision or "").strip():
        raise _invalid("assemblyDecision", "Разход от фонда иска решение на общото събрание")
    if not data.confirm_duplicate:
        _warn_if_duplicate(db, condominium_id, data, document)
    if data.paid_from == PaidFrom.CASH:
        # Nobody can pay out more cash than there is in the box.
        in_box = _locked_balance(db, condominium_id)
        if data.amount_cents > in_box:
            raise _invalid(
                "amountCents",
                f"В касата има {_euro(max(in_box, 0))}. "
                "Ако е платено от банковата сметка, избери „По сметка“.",
            )

    expense = Expense(
        condominium_id=condominium_id,
        amount_cents=data.amount_cents,
        paid_from=data.paid_from,
        spent_on=data.spent_on,
        category=data.category,
        supplier=data.supplier.strip(),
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
    db.flush()
    expense_params = {
        "expenseId": str(expense.id),
        "amountCents": expense.amount_cents,
        "supplier": expense.supplier,
    }
    building_id = notifications.building_of(db, condominium_id)
    notifications.notify(
        db,
        notifications.condominium_user_ids(db, condominium_id),
        building_id,
        Kind.EXPENSE_ADDED,
        expense_params | {"needsCheck": expense.needs_controller},
        skip=user.id,
    )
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
    notifications.notify(
        db,
        notifications.managers_of(db, expense.condominium_id)
        | notifications.controllers_of(db, expense.condominium_id),
        notifications.building_of(db, expense.condominium_id),
        Kind.EXPENSE_DISPUTED,
        {
            "expenseId": str(expense.id),
            "supplier": expense.supplier,
            "amountCents": expense.amount_cents,
            "author": user.full_name,
            "text": text.strip()[:160],
        },
        skip=user.id,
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
    notifications.notify(
        db,
        notifications.managers_of(db, expense.condominium_id),
        notifications.building_of(db, expense.condominium_id),
        Kind.EXPENSE_DECIDED,
        {
            "expenseId": str(expense.id),
            "supplier": expense.supplier,
            "amountCents": expense.amount_cents,
            "approved": approve,
            "by": user.full_name,
        },
        skip=user.id,
    )
    db.commit()
    return _expense_out(db, user, expense)


def reverse(db: DbSession, user: User, data: ReversalIn) -> None:
    """Cancels a receipt or an expense, with a reason. The original row stays; a new one cancels it.

    Only the manager reverses.
    """
    if (data.receipt_id is None) == (data.expense_id is None):
        raise _invalid("_", "Избери какво да се сторнира")
    target = db.get(CashReceipt, data.receipt_id) if data.receipt_id else db.get(Expense, data.expense_id)
    if target is None:
        raise _not_found()
    _require_manager(db, user, target.condominium_id)
    taken = select(Reversal.id).where(
        Reversal.receipt_id == data.receipt_id if data.receipt_id else Reversal.expense_id == data.expense_id
    )
    if db.scalar(taken):
        raise ApiError(
            409, ErrorCode.VALIDATION_FAILED, "Already reversed", {"_": "Записът вече е сторниран"}
        )
    if isinstance(target, CashReceipt) and target.payment.amount_cents > _locked_balance(
        db, target.condominium_id
    ):
        raise ApiError(
            409,
            ErrorCode.VALIDATION_FAILED,
            "The cash is already spent",
            {"_": "Парите от тази разписка вече са похарчени. Първо сторнирай разхода от касата."},
        )

    db.add(
        Reversal(
            condominium_id=target.condominium_id,
            receipt_id=data.receipt_id,
            expense_id=data.expense_id,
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
    all_expenses = db.scalars(select(Expense).where(Expense.condominium_id == condominium.id)).all()
    # Paid from the bank account: in the reports, but never through the cash box.
    expenses = [e for e in all_expenses if e.paid_from == PaidFrom.CASH]
    reversals = db.scalars(select(Reversal).where(Reversal.condominium_id == condominium.id)).all()
    reversed_receipts = {r.receipt_id for r in reversals if r.receipt_id}
    reversed_expenses = {r.expense_id for r in reversals if r.expense_id}
    receipt_by_id = {r.id: r for r in receipts}
    expense_by_id = {e.id: e for e in expenses}

    entries: list[BookEntryOut] = []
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
                title=e.supplier,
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
        elif rev.expense_id not in expense_by_id:
            continue
        else:
            original = expense_by_id[rev.expense_id]
            label, amount = original.supplier, original.amount_cents
        entries.append(
            BookEntryOut(
                kind="REVERSAL",
                id=rev.id,
                target_id=rev.receipt_id or rev.expense_id,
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
    return CashBookOut(
        condominium_id=condominium.id,
        balance_cents=sum(entry.amount_cents for entry in entries),
        undocumented_this_month_cents=sum(
            e.amount_cents
            for e in all_expenses  # whatever it was paid from, the document is missing
            if e.no_document and e.id not in reversed_expenses and e.spent_on >= month
        ),
        entries=entries,
        next_receipt_number=condominium.last_receipt_number + 1,
        can_record=manager,
    )


def cash_balance(db: DbSession, condominium_id: uuid.UUID) -> int:
    """Cash received minus cash spent, without reversed records."""
    income = db.scalar(
        select(func.coalesce(func.sum(Payment.amount_cents), 0))
        .join(CashReceipt, CashReceipt.payment_id == Payment.id)
        .where(
            CashReceipt.condominium_id == condominium_id, ~_reversed(Reversal.receipt_id == CashReceipt.id)
        )
    )
    return int(income) - _spent(db, condominium_id, PaidFrom.CASH)


def spent_from_account(db: DbSession, condominium_id: uuid.UUID) -> int:
    """Expenses paid from the bank account, without reversed records."""
    return _spent(db, condominium_id, PaidFrom.ACCOUNT)


def _spent(db: DbSession, condominium_id: uuid.UUID, source: PaidFrom) -> int:
    return int(
        db.scalar(
            select(func.coalesce(func.sum(Expense.amount_cents), 0)).where(
                Expense.condominium_id == condominium_id,
                Expense.paid_from == source,
                ~_reversed(Reversal.expense_id == Expense.id),
            )
        )
    )


def _locked_balance(db: DbSession, condominium_id: uuid.UUID) -> int:
    """The balance, with the condominium's row locked: two payouts at once cannot both use the last cash."""
    db.scalar(select(Condominium.id).where(Condominium.id == condominium_id).with_for_update())
    return cash_balance(db, condominium_id)


def _euro(cents: int) -> str:
    return f"{cents // 100},{cents % 100:02d} €"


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
        person = db.get(Person, data.person_id)
        if person is not None and person.user_id is not None:
            notifications.notify(
                db,
                [person.user_id],
                notifications.building_of(db, condominium_id),
                Kind.CONTROLLER_APPOINTED,
                {"by": user.full_name},
                skip=user.id,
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
        paid_from=expense.paid_from,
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
        f"{MONTH_NAMES[m.month - 1]} {m.year} ({len(items)} {'категория' if len(items) == 1 else 'категории'})"  # noqa: E501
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
