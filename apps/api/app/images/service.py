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

from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings import access
from app.buildings.models import Building, Condominium
from app.errors import ApiError, ErrorCode
from app.images.models import Image

MAX_BYTES = 5 * 1024 * 1024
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
    image = Image(content_type=kind, size=len(raw), data=raw, uploaded_by_id=user.id)
    db.add(image)
    db.commit()
    return image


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
