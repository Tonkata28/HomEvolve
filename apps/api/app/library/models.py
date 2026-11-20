"""Tables of the library: documents uploaded by the manager, and offers grouped by topic.

The files themselves live in the `documents` table of the cash module (in PostgreSQL, up to 5 MB,
JPG, PNG or PDF), so one upload path and one download path serve every file of the building.
"""

import enum
import uuid
from datetime import date, datetime

from sqlalchemy import Date, Enum, ForeignKey, Index, Integer, String, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import Timestamp
from app.buildings.models import _created_at, _uuid_pk
from app.cash.models import Document
from app.db import Base


class LibraryCategory(enum.StrEnum):
    """The shelves a manager uploads to. Offers have their own tables; "my documents" are automatic."""

    PROTOCOLS = "PROTOCOLS"  # e.g. scanned protocols and invitations from before the app
    FINANCE = "FINANCE"  # reports, invoices that are not tied to a cash expense
    RULES = "RULES"  # rules of the condominium, maintenance contracts
    TECHNICAL = "TECHNICAL"  # lift papers, the building's technical passport


def _user() -> Mapped[uuid.UUID | None]:
    return mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))


class LibraryItem(Base):
    __tablename__ = "library_items"
    __table_args__ = (Index("library_items_condominium_idx", "condominium_id", "category"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    condominium_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("condominiums.id", ondelete="CASCADE")
    )
    category: Mapped[LibraryCategory] = mapped_column(Enum(LibraryCategory, name="LibraryCategory"))
    title: Mapped[str] = mapped_column(String)
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="RESTRICT")
    )
    created_by_id: Mapped[uuid.UUID | None] = _user()
    created_by_name: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = _created_at()
    # Taken down by the manager; kept for the record, no longer listed.
    removed_at: Mapped[datetime | None] = mapped_column(Timestamp)

    document: Mapped[Document] = relationship()


class OfferTopic(Base):
    """One job the building needs done, e.g. "Ремонт на покрива", with the offers collected for it."""

    __tablename__ = "offer_topics"

    id: Mapped[uuid.UUID] = _uuid_pk()
    condominium_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("condominiums.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String)
    note: Mapped[str | None] = mapped_column(String)  # e.g. "за събранието на 12 февруари"
    created_by_id: Mapped[uuid.UUID | None] = _user()
    created_at: Mapped[datetime] = _created_at()
    removed_at: Mapped[datetime | None] = mapped_column(Timestamp)  # gone with its last offer

    offers: Mapped[list["Offer"]] = relationship(
        order_by="Offer.amount_cents",
        primaryjoin="and_(Offer.topic_id == OfferTopic.id, Offer.removed_at.is_(None))",
    )


class Offer(Base):
    __tablename__ = "offers"
    __table_args__ = (
        # At most one chosen offer per topic.
        Index(
            "offers_one_chosen_idx", "topic_id", unique=True, postgresql_where=text("chosen_at IS NOT NULL")
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    topic_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("offer_topics.id", ondelete="CASCADE"), index=True
    )
    company: Mapped[str] = mapped_column(String)
    amount_cents: Mapped[int] = mapped_column(Integer)
    valid_until: Mapped[date | None] = mapped_column(Date)
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="RESTRICT")
    )
    created_by_id: Mapped[uuid.UUID | None] = _user()
    created_by_name: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = _created_at()
    # Chosen by the general meeting; the manager records it with a short note.
    chosen_at: Mapped[datetime | None] = mapped_column(Timestamp)
    chosen_note: Mapped[str | None] = mapped_column(String)
    # Taken down by the manager; kept for the record, no longer listed.
    removed_at: Mapped[datetime | None] = mapped_column(Timestamp)
