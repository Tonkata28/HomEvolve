"""The documents hub (DOC01) and the offers.

Who sees what:
- everybody in a condominium sees its rules, technical documents, published protocols, the
  invoices of its expenses (FIN10) and its offers;
- "Моите документи" are the cash receipts of my own apartments, seen only by me (and the manager);
- only a manager uploads, takes down, adds offers and records the chosen one.
"""

import uuid

from sqlalchemy import select, update
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings import access
from app.buildings.models import Condominium, ManagementMode, Occupancy, Ownership, Person
from app.cash.models import CashReceipt, Document, Expense
from app.db import utcnow
from app.errors import ApiError, ErrorCode
from app.finance.models import Payment
from app.library.models import LibraryCategory, LibraryItem, Offer, OfferTopic
from app.library.schemas import (
    ChooseIn,
    ItemOut,
    LibraryItemIn,
    LibraryOut,
    ManagedOut,
    OfferIn,
    OfferOut,
    Shelf,
    ShelfOut,
    TopicIn,
    TopicOut,
)
from app.meetings.models import Meeting, Protocol, ProtocolStatus
from app.notifications import service as notifications

RECENT = 5
SHELVES: list[Shelf] = ["PROTOCOLS", "FINANCE", "OFFERS", "RULES", "TECHNICAL", "MINE"]


def library(db: DbSession, user: User, building_id: uuid.UUID) -> LibraryOut:
    condos = _member_condominiums(db, user, building_id)
    items = {shelf: _shelf(db, user, building_id, condos, shelf) for shelf in SHELVES if shelf != "OFFERS"}
    offers = db.scalars(
        select(Offer)
        .join(OfferTopic)
        .where(OfferTopic.condominium_id.in_([c.id for c in condos]), Offer.removed_at.is_(None))
    ).all()
    shelves = [
        ShelfOut(key=shelf, count=len(offers) if shelf == "OFFERS" else len(items[shelf]))
        for shelf in SHELVES
    ]
    # "Последно добавени": what the management put up, not receipts or protocols made in the app.
    uploaded = [
        i
        for shelf in ("PROTOCOLS", "FINANCE", "RULES", "TECHNICAL")
        for i in items[shelf]
        if i.meeting_id is None
    ]
    uploaded += [
        ItemOut(
            id=o.id,
            shelf="OFFERS",
            title=f"{_topic_title(db, o)} · {o.company}",
            created_at=o.created_at,
            amount_cents=o.amount_cents,
            document_id=o.document_id,
        )
        for o in offers
    ]
    recent = sorted(uploaded, key=lambda i: i.created_at, reverse=True)[:RECENT]
    managed = [ManagedOut(id=c.id, label=_label(c)) for c in condos if access.is_manager(db, user, c.id)]
    return LibraryOut(shelves=shelves, recent=recent, managed=managed)


def shelf(db: DbSession, user: User, building_id: uuid.UUID, key: Shelf) -> list[ItemOut]:
    if key == "OFFERS":
        raise _invalid("shelf", "Офертите имат свой адрес")
    condos = _member_condominiums(db, user, building_id)
    return _shelf(db, user, building_id, condos, key)


def add_item(db: DbSession, user: User, condominium_id: uuid.UUID, data: LibraryItemIn) -> ItemOut:
    _require_manager(db, user, condominium_id)
    _require_document(db, data.document_id, condominium_id)
    item = LibraryItem(
        condominium_id=condominium_id,
        category=data.category,
        title=data.title.strip(),
        document_id=data.document_id,
        created_by_id=user.id,
        created_by_name=user.full_name,
    )
    db.add(item)
    db.flush()
    notifications.notify(
        db,
        notifications.condominium_user_ids(db, condominium_id),
        notifications.building_of(db, condominium_id),
        notifications.Kind.DOCUMENT_ADDED,
        {"itemId": str(item.id), "title": item.title, "category": item.category.value},
        skip=user.id,
    )
    db.commit()
    return _item_out(item, can_remove=True)


def remove_item(db: DbSession, user: User, item_id: uuid.UUID) -> None:
    item = db.get(LibraryItem, item_id)
    if item is None or item.removed_at is not None or not access.is_member(db, user, item.condominium_id):
        raise _not_found()
    _require_manager(db, user, item.condominium_id)
    item.removed_at = utcnow()
    db.commit()


# ── offers ──


def topics(db: DbSession, user: User, building_id: uuid.UUID) -> list[TopicOut]:
    condos = _member_condominiums(db, user, building_id)
    found = db.scalars(
        select(OfferTopic)
        .where(OfferTopic.condominium_id.in_([c.id for c in condos]), OfferTopic.removed_at.is_(None))
        .order_by(OfferTopic.created_at.desc())
    ).all()
    out = [_topic_out(db, user, t) for t in found]
    # Jobs still being decided first; the ones with a chosen offer below.
    return sorted(out, key=lambda t: any(o.chosen for o in t.offers))


def create_topic(db: DbSession, user: User, condominium_id: uuid.UUID, data: TopicIn) -> TopicOut:
    _require_manager(db, user, condominium_id)
    topic = OfferTopic(
        condominium_id=condominium_id,
        title=data.title.strip(),
        note=(data.note or "").strip() or None,
        created_by_id=user.id,
    )
    db.add(topic)
    db.flush()
    notifications.notify(
        db,
        notifications.condominium_user_ids(db, condominium_id),
        notifications.building_of(db, condominium_id),
        notifications.Kind.OFFER_TOPIC,
        {"topicId": str(topic.id), "title": topic.title},
        skip=user.id,
    )
    db.commit()
    return _topic_out(db, user, topic)


def add_offer(db: DbSession, user: User, topic_id: uuid.UUID, data: OfferIn) -> TopicOut:
    topic = _topic(db, user, topic_id)
    _require_manager(db, user, topic.condominium_id)
    if data.document_id is not None:
        _require_document(db, data.document_id, topic.condominium_id)
    db.add(
        Offer(
            topic_id=topic.id,
            company=data.company.strip(),
            amount_cents=data.amount_cents,
            valid_until=data.valid_until,
            document_id=data.document_id,
            created_by_id=user.id,
            created_by_name=user.full_name,
        )
    )
    notifications.notify(
        db,
        notifications.condominium_user_ids(db, topic.condominium_id),
        notifications.building_of(db, topic.condominium_id),
        notifications.Kind.OFFER_ADDED,
        {
            "topicId": str(topic.id),
            "title": topic.title,
            "company": data.company.strip(),
            "amountCents": data.amount_cents,
        },
        skip=user.id,
    )
    db.commit()
    db.refresh(topic)
    return _topic_out(db, user, topic)


def choose(db: DbSession, user: User, offer_id: uuid.UUID, data: ChooseIn) -> TopicOut:
    """Records the offer the general meeting chose. Choosing again moves the mark."""
    offer = _offer(db, offer_id)
    topic = _topic(db, user, offer.topic_id)
    _require_manager(db, user, topic.condominium_id)
    db.execute(update(Offer).where(Offer.topic_id == topic.id).values(chosen_at=None, chosen_note=None))
    db.flush()
    offer.chosen_at = utcnow()
    offer.chosen_note = (data.note or "").strip() or None
    notifications.notify(
        db,
        notifications.condominium_user_ids(db, topic.condominium_id),
        notifications.building_of(db, topic.condominium_id),
        notifications.Kind.OFFER_CHOSEN,
        {
            "topicId": str(topic.id),
            "title": topic.title,
            "company": offer.company,
            "amountCents": offer.amount_cents,
        },
        skip=user.id,
    )
    db.commit()
    db.refresh(topic)
    return _topic_out(db, user, topic)


def remove_offer(db: DbSession, user: User, offer_id: uuid.UUID) -> None:
    """Takes an offer down. A repair job left without offers goes with it."""
    offer = _offer(db, offer_id)
    topic = _topic(db, user, offer.topic_id)
    _require_manager(db, user, topic.condominium_id)
    now = utcnow()
    offer.removed_at = now
    offer.chosen_at = None
    db.flush()
    db.refresh(topic)
    if not topic.offers:
        topic.removed_at = now
    db.commit()


# ── helpers ──


def _offer(db: DbSession, offer_id: uuid.UUID) -> Offer:
    offer = db.get(Offer, offer_id)
    if offer is None or offer.removed_at is not None:
        raise _not_found()
    return offer


def _shelf(
    db: DbSession, user: User, building_id: uuid.UUID, condos: list[Condominium], key: Shelf
) -> list[ItemOut]:
    ids = [c.id for c in condos]
    if key == "MINE":
        return _my_receipts(db, user, ids)
    uploaded = [
        _item_out(i, can_remove=access.is_manager(db, user, i.condominium_id))
        for i in db.scalars(
            select(LibraryItem).where(
                LibraryItem.condominium_id.in_(ids),
                LibraryItem.category == LibraryCategory(key),
                LibraryItem.removed_at.is_(None),
            )
        )
    ]
    # Protocols and invoices also come from Meetings and the cash book. Those are official
    # records (the cash book cannot change at all), so they are listed but never removed here.
    kept = _kept_elsewhere(db, ids, key)
    return sorted(uploaded + kept, key=lambda i: i.created_at, reverse=True)


def _kept_elsewhere(db: DbSession, ids: list[uuid.UUID], key: Shelf) -> list[ItemOut]:
    if key == "PROTOCOLS":
        meetings = db.scalars(
            select(Meeting)
            .where(
                Meeting.condominium_id.in_(ids),
                Meeting.id.in_(
                    select(Protocol.meeting_id).where(Protocol.status == ProtocolStatus.PUBLISHED)
                ),
            )
            .order_by(Meeting.starts_at.desc())
        ).all()
        return [
            ItemOut(
                id=m.id,
                shelf="PROTOCOLS",
                title=None,
                created_at=m.starts_at,
                meeting_kind=m.kind.value,
                meeting_starts_at=m.starts_at,
                meeting_id=m.id,
            )
            for m in meetings
        ]
    if key == "FINANCE":
        expenses = db.scalars(
            select(Expense)
            .where(Expense.condominium_id.in_(ids), Expense.document_id.is_not(None))
            .order_by(Expense.created_at.desc())
        ).all()
        return [
            ItemOut(
                id=e.id,
                shelf="FINANCE",
                title=e.description,
                created_at=e.created_at,
                amount_cents=e.amount_cents,
                document_id=e.document_id,
            )
            for e in expenses
        ]
    return []


def _my_receipts(db: DbSession, user: User, ids: list[uuid.UUID]) -> list[ItemOut]:
    """The cash receipts of the apartments I own or live in."""
    mine = set()
    for table in (Ownership, Occupancy):
        mine.update(
            db.scalars(
                select(table.unit_id)
                .join(Person, Person.id == table.person_id)
                .where(Person.user_id == user.id, table.ended_at.is_(None))
            )
        )
    rows = db.execute(
        select(CashReceipt, Payment.amount_cents)
        .join(Payment, Payment.id == CashReceipt.payment_id)
        .where(CashReceipt.condominium_id.in_(ids), CashReceipt.unit_id.in_(mine))
        .order_by(CashReceipt.created_at.desc())
    ).all()
    return [
        ItemOut(
            id=r.id,
            shelf="MINE",
            title=str(r.number),
            created_at=r.created_at,
            amount_cents=amount,
            receipt_id=r.id,
        )
        for r, amount in rows
    ]


def _member_condominiums(db: DbSession, user: User, building_id: uuid.UUID) -> list[Condominium]:
    condos = [
        c
        for c in db.scalars(select(Condominium).where(Condominium.building_id == building_id))
        if access.is_member(db, user, c.id)
    ]
    if not condos:
        raise _not_found()  # someone outside learns nothing, not even that the building exists
    return condos


def _label(condominium: Condominium) -> str:
    """The same names as the condominium picker in Finance."""
    if condominium.building.management_mode == ManagementMode.TOGETHER:
        return "Цялата сграда"
    return "Вход " + ", ".join(e.name for e in condominium.entrances)


def _topic(db: DbSession, user: User, topic_id: uuid.UUID) -> OfferTopic:
    topic = db.get(OfferTopic, topic_id)
    if topic is None or topic.removed_at is not None or not access.is_member(db, user, topic.condominium_id):
        raise _not_found()
    return topic


def _topic_title(db: DbSession, offer: Offer) -> str:
    topic = db.get(OfferTopic, offer.topic_id)
    return topic.title if topic else ""


def _topic_out(db: DbSession, user: User, topic: OfferTopic) -> TopicOut:
    lowest = min((o.amount_cents for o in topic.offers), default=None)
    several = len(topic.offers) > 1
    return TopicOut(
        id=topic.id,
        condominium_id=topic.condominium_id,
        title=topic.title,
        note=topic.note,
        offers=[
            OfferOut(
                id=o.id,
                company=o.company,
                amount_cents=o.amount_cents,
                valid_until=o.valid_until,
                document_id=o.document_id,
                lowest=several and o.amount_cents == lowest,
                chosen=o.chosen_at is not None,
                chosen_note=o.chosen_note,
                created_at=o.created_at,
            )
            for o in topic.offers
        ],
        can_manage=access.is_manager(db, user, topic.condominium_id),
        created_at=topic.created_at,
    )


def _item_out(item: LibraryItem, can_remove: bool) -> ItemOut:
    return ItemOut(
        id=item.id,
        shelf=item.category.value,
        title=item.title,
        created_at=item.created_at,
        document_id=item.document_id,
        can_remove=can_remove,
    )


def _require_document(db: DbSession, document_id: uuid.UUID, condominium_id: uuid.UUID) -> None:
    document = db.get(Document, document_id)
    if document is None or document.condominium_id != condominium_id:
        raise _invalid("documentId", "Качи файла отново")


def _require_manager(db: DbSession, user: User, condominium_id: uuid.UUID) -> None:
    if not access.is_manager(db, user, condominium_id):
        raise ApiError(403, ErrorCode.FORBIDDEN, "Only the manager")


def _invalid(field: str, message: str) -> ApiError:
    return ApiError(400, ErrorCode.VALIDATION_FAILED, "Invalid library request", {field: message})


def _not_found() -> ApiError:
    return ApiError(404, ErrorCode.NOT_FOUND, "Not found")
