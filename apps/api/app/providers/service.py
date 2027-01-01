"""„Услуги“: firms and tradespeople for a building, by category.

1. Google Maps: the real firms of the town, asked for each time a list or a firm is opened
   (app/providers/google.py) and never stored. Tapping one opens its details from Google.
2. Препоръчани от съседи: anyone in a building recommends someone with stars; shown at once to
   every building in the same region. The same phone again only adds stars to the first entry.

Only people in the building see its services; a manager picks the region when the town is unknown.
"""

import re
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings import access
from app.buildings.models import Building, Condominium
from app.db import utcnow
from app.errors import ApiError, ErrorCode
from app.providers import google
from app.providers.categories import SEARCH, Category
from app.providers.models import ServiceProvider, ServiceReview
from app.providers.regions import REGIONS, region_name, towns
from app.providers.schemas import (
    GoogleOut,
    GooglePlaceOut,
    PlaceDetailsOut,
    PlaceReviewOut,
    PlacesOut,
    ProviderOut,
    RecommendIn,
    RegionIn,
    RegionOut,
    ReviewIn,
    ReviewOut,
    ServicesHomeOut,
    TownOut,
)
from app.rate_limit import limiter, limiter_enabled

GOOGLE_CALLS_PER_MINUTE = 30
PLACE_ID = re.compile(r"[A-Za-z0-9_-]{1,300}")


def places() -> PlacesOut:
    return PlacesOut(
        regions=[RegionOut(code=code, name=name) for code, (name, _) in REGIONS.items()],
        towns=[TownOut(name=name, region=code) for name, code in towns()],
    )


def home(db: DbSession, user: User, building_id: uuid.UUID) -> ServicesHomeOut:
    building = _building(db, user, building_id)
    counts: dict[str, int] = {}
    if building.region:
        counts = dict(
            db.execute(
                select(ServiceProvider.category, func.count())
                .where(*_visible_in(building.region))
                .group_by(ServiceProvider.category)
            ).all()
        )
    return ServicesHomeOut(
        city=building.city,
        region=building.region,
        region_name=region_name(building.region),
        can_set_region=_manages(db, user, building),
        counts=counts,
    )


def set_region(db: DbSession, user: User, building_id: uuid.UUID, data: RegionIn) -> ServicesHomeOut:
    building = _building(db, user, building_id)
    if not _manages(db, user, building):
        raise _forbidden()
    building.region = data.region
    db.commit()
    return home(db, user, building_id)


def providers(db: DbSession, user: User, building_id: uuid.UUID, category: Category) -> list[ProviderOut]:
    building = _building(db, user, building_id)
    if not building.region:
        return []
    found = db.scalars(
        select(ServiceProvider).where(*_visible_in(building.region), ServiceProvider.category == category)
    ).all()
    out = [_out(p, user, building) for p in found]
    return sorted(out, key=lambda p: (-(p.rating or 0), -p.rating_count, p.name))


def google_places(db: DbSession, user: User, building_id: uuid.UUID, category: Category) -> GoogleOut:
    building = _building(db, user, building_id)
    _limit(user)
    town = building.city.strip()
    if not town:
        return GoogleOut(status="NO_TOWN", places=[])
    result = google.search(SEARCH[category], town)
    return GoogleOut(status=result.status, places=[_place_out(p) for p in result.places])  # type: ignore[arg-type]


def place_details(db: DbSession, user: User, building_id: uuid.UUID, place_id: str) -> PlaceDetailsOut:
    _building(db, user, building_id)
    if not PLACE_ID.fullmatch(place_id):
        raise _not_found()
    _limit(user)
    status, found = google.details(place_id)
    if status == "NOT_FOUND":
        raise _not_found()
    if found is None:
        return PlaceDetailsOut(
            status=status,  # type: ignore[arg-type]
            id=place_id,
            name="",
            kind=None,
            summary=None,
            address=None,
            phone=None,
            website=None,
            maps_url=None,
            rating=None,
            rating_count=0,
            open_now=None,
            hours=[],
            reviews=[],
        )
    place = found.place
    return PlaceDetailsOut(
        status=status,  # type: ignore[arg-type]
        id=place.id,
        name=place.name,
        kind=found.kind,
        summary=found.summary,
        address=place.address,
        phone=place.phone,
        website=place.website,
        maps_url=place.maps_url,
        rating=place.rating,
        rating_count=place.rating_count,
        open_now=found.open_now,
        hours=found.hours,
        reviews=[
            PlaceReviewOut(
                author_name=r.author_name, author_url=r.author_url, rating=r.rating, text=r.text, when=r.when
            )
            for r in found.reviews
        ],
    )


def recommend(
    db: DbSession, user: User, building_id: uuid.UUID, category: Category, data: RecommendIn
) -> ProviderOut:
    building = _building(db, user, building_id)
    if not building.region:
        raise _invalid("region", "Първо управителят трябва да избере областта на сградата")
    # The same tradesperson recommended again in the region: one entry with more stars.
    provider = db.scalar(
        select(ServiceProvider).where(
            *_visible_in(building.region),
            ServiceProvider.category == category,
            ServiceProvider.phone == data.phone,
        )
    )
    if provider is None:
        provider = ServiceProvider(
            category=category,
            region=building.region,
            name=data.name,
            phone=data.phone,
            description=data.note.strip(),
            building_id=building.id,
            created_by_id=user.id,
        )
        db.add(provider)
        db.flush()
    _save_review(db, user, provider, data.rating, data.comment)
    db.commit()
    db.refresh(provider)
    return _out(provider, user, building)


def review(
    db: DbSession, user: User, provider_id: uuid.UUID, building_id: uuid.UUID, data: ReviewIn
) -> ProviderOut:
    building = _building(db, user, building_id)
    provider = db.get(ServiceProvider, provider_id)
    if provider is None or provider.removed_at is not None or provider.region != building.region:
        raise _not_found()
    _save_review(db, user, provider, data.rating, data.comment)
    db.commit()
    db.refresh(provider)
    return _out(provider, user, building)


def remove(db: DbSession, user: User, provider_id: uuid.UUID) -> None:
    provider = db.get(ServiceProvider, provider_id)
    if provider is None or provider.removed_at is not None:
        raise _not_found()
    if provider.created_by_id != user.id:
        raise _forbidden()
    provider.removed_at = utcnow()
    db.commit()


# ── helpers ──


def _visible_in(region: str):
    return (ServiceProvider.removed_at.is_(None), ServiceProvider.region == region)


def _limit(user: User) -> None:
    """Each search costs; a person tapping around stays far below this."""
    if limiter_enabled() and not limiter.hit(f"google-places:{user.id}", GOOGLE_CALLS_PER_MINUTE):
        raise ApiError(429, ErrorCode.RATE_LIMITED, "Too many searches")


def _place_out(p: google.Place) -> GooglePlaceOut:
    return GooglePlaceOut(
        id=p.id,
        name=p.name,
        address=p.address,
        phone=p.phone,
        rating=p.rating,
        rating_count=p.rating_count,
        maps_url=p.maps_url,
        website=p.website,
    )


def _save_review(db: DbSession, user: User, provider: ServiceProvider, rating: int, comment: str) -> None:
    existing = db.scalar(
        select(ServiceReview).where(
            ServiceReview.provider_id == provider.id, ServiceReview.user_id == user.id
        )
    )
    if existing is None:
        db.add(
            ServiceReview(
                provider_id=provider.id,
                user_id=user.id,
                author_name=_short_name(user.full_name),
                rating=rating,
                comment=comment.strip(),
            )
        )
    else:
        existing.rating = rating
        existing.comment = comment.strip()
        existing.created_at = utcnow()
    db.flush()


def _short_name(full_name: str) -> str:
    """ "Мария Иванова" → "Мария И.": neighbours in other buildings see only this."""
    parts = full_name.split()
    if len(parts) < 2:
        return full_name.strip()
    return f"{parts[0]} {parts[-1][0]}."


def _out(provider: ServiceProvider, user: User, building: Building) -> ProviderOut:
    reviews = provider.reviews
    rating = round(sum(r.rating for r in reviews) / len(reviews), 1) if reviews else None
    return ProviderOut(
        id=provider.id,
        category=provider.category,  # type: ignore[arg-type]
        name=provider.name,
        phone=provider.phone,
        description=provider.description,
        rating=rating,
        rating_count=len(reviews),
        reviews=[
            ReviewOut(
                author_name=r.author_name,
                rating=r.rating,
                comment=r.comment,
                created_at=r.created_at,
                mine=r.user_id == user.id,
            )
            for r in reviews
        ],
        from_my_building=provider.building_id == building.id,
        can_remove=provider.created_by_id == user.id,
        created_at=provider.created_at,
    )


def _building(db: DbSession, user: User, building_id: uuid.UUID) -> Building:
    building = db.get(Building, building_id)
    if building is None or building.deleted_at is not None or not access.in_building(db, user, building_id):
        raise _not_found()  # someone outside learns nothing, not even that the building exists
    return building


def _manages(db: DbSession, user: User, building: Building) -> bool:
    return any(
        access.is_manager(db, user, c.id)
        for c in db.scalars(select(Condominium).where(Condominium.building_id == building.id))
    )


def _invalid(field: str, message: str) -> ApiError:
    return ApiError(400, ErrorCode.VALIDATION_FAILED, "Invalid services request", {field: message})


def _not_found() -> ApiError:
    return ApiError(404, ErrorCode.NOT_FOUND, "Not found")


def _forbidden() -> ApiError:
    return ApiError(403, ErrorCode.FORBIDDEN, "Forbidden")
