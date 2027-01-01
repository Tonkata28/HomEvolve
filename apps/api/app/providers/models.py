"""Tables of „Услуги“: tradespeople and firms recommended by neighbours, with their stars.

What Google Maps returns is never stored (its terms allow keeping only the place id); it is asked
for every time the list is opened. Only what people enter in HomEvolve is kept here.
"""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, SmallInteger, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import Timestamp
from app.buildings.models import _created_at, _uuid_pk
from app.db import Base


def _user() -> Mapped[uuid.UUID | None]:
    return mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))


class ServiceProvider(Base):
    __tablename__ = "service_providers"
    __table_args__ = (Index("service_providers_region_idx", "region", "category"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    category: Mapped[str] = mapped_column(String)  # app/providers/categories.py
    region: Mapped[str] = mapped_column(String)  # app/providers/regions.py
    name: Mapped[str] = mapped_column(String)
    phone: Mapped[str] = mapped_column(String)
    description: Mapped[str] = mapped_column(String, default="", server_default="")
    building_id: Mapped[uuid.UUID | None] = mapped_column(  # where a recommendation came from
        UUID(as_uuid=True), ForeignKey("buildings.id", ondelete="SET NULL")
    )
    created_by_id: Mapped[uuid.UUID | None] = _user()
    created_at: Mapped[datetime] = _created_at()
    removed_at: Mapped[datetime | None] = mapped_column(Timestamp)

    reviews: Mapped[list["ServiceReview"]] = relationship(order_by="ServiceReview.created_at.desc()")


class ServiceReview(Base):
    """One person's stars for a provider, with a few words. One per person; a new one replaces it."""

    __tablename__ = "service_reviews"
    __table_args__ = (UniqueConstraint("provider_id", "user_id", name="service_reviews_one_per_user"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    provider_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("service_providers.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    author_name: Mapped[str] = mapped_column(String)  # first name and initial, as shown
    rating: Mapped[int] = mapped_column(SmallInteger)  # 1–5
    comment: Mapped[str] = mapped_column(String, default="", server_default="")
    created_at: Mapped[datetime] = _created_at()
