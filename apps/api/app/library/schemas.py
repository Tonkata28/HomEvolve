"""Request and response shapes of the library: the documents hub and the offers."""

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import Field

from app.auth.schemas import CamelModel
from app.library.models import LibraryCategory

# Every shelf of the hub. RULES and TECHNICAL hold uploaded files; the others list what other
# modules keep: published protocols, invoices of expenses, my cash receipts, and the offers.
Shelf = Literal["PROTOCOLS", "FINANCE", "OFFERS", "RULES", "TECHNICAL", "MINE"]


class ShelfOut(CamelModel):
    key: Shelf
    count: int


class ItemOut(CamelModel):
    """One entry on a shelf. What it opens depends on which id is filled in."""

    id: uuid.UUID
    shelf: Shelf
    title: str | None  # None for a protocol: the app names it after the kind of meeting
    created_at: datetime
    amount_cents: int | None = None
    meeting_kind: str | None = None
    meeting_starts_at: datetime | None = None
    document_id: uuid.UUID | None = None  # a file: GET /documents/{id}
    meeting_id: uuid.UUID | None = None  # a protocol: GET /meetings/{id}/protocol.pdf
    receipt_id: uuid.UUID | None = None  # a cash receipt: the receipt screen
    can_remove: bool = False


class ManagedOut(CamelModel):
    id: uuid.UUID
    label: str  # "Вход А", or the building's name when it is managed as a whole


class LibraryOut(CamelModel):
    shelves: list[ShelfOut]
    recent: list[ItemOut]
    # Where this person may upload; empty for everybody but managers.
    managed: list[ManagedOut]


class LibraryItemIn(CamelModel):
    category: LibraryCategory
    title: str = Field(min_length=2, max_length=120)
    document_id: uuid.UUID


class TopicIn(CamelModel):
    title: str = Field(min_length=2, max_length=120)
    note: str | None = Field(default=None, max_length=120)


class OfferIn(CamelModel):
    company: str = Field(min_length=2, max_length=120)
    amount_cents: int = Field(gt=0, le=100_000_000)
    valid_until: date | None = None
    document_id: uuid.UUID | None = None


class ChooseIn(CamelModel):
    note: str | None = Field(default=None, max_length=120)


class OfferOut(CamelModel):
    id: uuid.UUID
    company: str
    amount_cents: int
    valid_until: date | None
    document_id: uuid.UUID | None
    lowest: bool
    chosen: bool
    chosen_note: str | None
    created_at: datetime


class TopicOut(CamelModel):
    id: uuid.UUID
    condominium_id: uuid.UUID
    title: str
    note: str | None
    offers: list[OfferOut]
    can_manage: bool
    created_at: datetime
