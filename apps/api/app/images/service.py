"""Profile photos of buildings and people, kept in PostgreSQL (docs/decisions.md: no file storage).

The same rules as every other upload: at most 5 MB, and only JPEG or PNG, decided by the first
bytes of the file, never by its name or the type the browser claims. The app shrinks the photo to
1024 px before sending, so a photo is usually 100-300 KB.

A photo is shown with a plain <img> (a list of buildings, a contact card), so reading one needs no
sign-in: its address contains a random 128-bit id that cannot be guessed, the way photo services
work. Nothing else about a person is reachable through it.
"""

import base64
import binascii
import uuid
from datetime import timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings import access
from app.buildings.models import Building, Condominium
from app.db import utcnow
from app.errors import ApiError, ErrorCode
from app.images.models import Image

MAX_BYTES = 5 * 1024 * 1024
# Photos live in the database, and the free database is small (0.5 GB). Without a cap one account
# could fill it in minutes, so each person may upload this much per day. A real person changes a
# profile or building photo a few times at most.
DAILY_UPLOADS = 20
DAILY_BYTES = 25 * 1024 * 1024
# An upload that never became anybody's photo (the person picked another one, or left) is kept
# this long, then removed.
UNUSED_KEPT = timedelta(hours=24)
SIGNATURES = {"image/jpeg": b"\xff\xd8\xff", "image/png": b"\x89PNG"}


def url_of(image_id: uuid.UUID | None) -> str | None:
    """Relative to the API ("/images/…"); the app puts its API address in front."""
    return f"/images/{image_id}" if image_id else None


def upload(db: DbSession, user: User, data: str) -> Image:
    try:
        raw = base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError) as error:
        raise _invalid("Файлът не е снимка") from error
    if len(raw) > MAX_BYTES:
        raise _invalid("Снимката е над 5 MB")
    kind = next((k for k, magic in SIGNATURES.items() if raw.startswith(magic)), None)
    if kind is None:
        raise _invalid("Само снимки JPG или PNG")
    _forget_unused(db, user)
    since = utcnow() - timedelta(days=1)
    count, total = db.execute(
        select(func.count(Image.id), func.coalesce(func.sum(Image.size), 0)).where(
            Image.uploaded_by_id == user.id, Image.created_at > since
        )
    ).one()
    if count >= DAILY_UPLOADS or total + len(raw) > DAILY_BYTES:
        raise ApiError(429, ErrorCode.RATE_LIMITED, "Too many photos today", {"data": "Опитай отново утре"})
    image = Image(content_type=kind, size=len(raw), data=raw, uploaded_by_id=user.id)
    db.add(image)
    db.commit()
    return image


def _forget_unused(db: DbSession, user: User) -> None:
    """Removes this person's old uploads that are nobody's photo. Runs on the next upload.

    No scheduler is needed: only someone who uploads can leave unused photos behind, and they
    are cleaned up the next time that person uploads.
    """
    used = (
        select(User.photo_id)
        .where(User.photo_id.is_not(None))
        .union(select(Building.photo_id).where(Building.photo_id.is_not(None)))
    )
    db.execute(
        delete(Image).where(
            Image.uploaded_by_id == user.id,
            Image.created_at < utcnow() - UNUSED_KEPT,
            Image.id.not_in(used),
        )
    )


def set_user_photo(db: DbSession, user: User, image_id: uuid.UUID | None) -> str | None:
    user.photo_id = _own(db, user, image_id)
    db.commit()
    return url_of(user.photo_id)


def set_building_photo(
    db: DbSession, user: User, building_id: uuid.UUID, image_id: uuid.UUID | None
) -> str | None:
    building = db.get(Building, building_id)
    if building is None or not access.in_building(db, user, building_id):
        raise ApiError(404, ErrorCode.NOT_FOUND, "Not found")
    condominiums = [c.id for c in db.query(Condominium).filter(Condominium.building_id == building_id)]
    if not any(access.is_manager(db, user, c) for c in condominiums):
        raise ApiError(403, ErrorCode.FORBIDDEN, "Only the manager")
    building.photo_id = _own(db, user, image_id)
    building.photo_url = url_of(building.photo_id)
    db.commit()
    return building.photo_url


def read(db: DbSession, image_id: uuid.UUID) -> Image:
    image = db.get(Image, image_id)
    if image is None:
        raise ApiError(404, ErrorCode.NOT_FOUND, "Not found")
    return image


def _own(db: DbSession, user: User, image_id: uuid.UUID | None) -> uuid.UUID | None:
    """Only a photo I uploaded myself can become my (or my building's) photo."""
    if image_id is None:
        return None
    image = db.get(Image, image_id)
    if image is None or image.uploaded_by_id != user.id:
        raise _invalid("Снимката не е намерена")
    return image.id


def _invalid(message: str) -> ApiError:
    return ApiError(400, ErrorCode.VALIDATION_FAILED, message, {"data": message})
