import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import Field
from sqlalchemy.orm import Session as DbSession

from app.auth.router import CurrentUser
from app.auth.schemas import CamelModel
from app.db import get_db
from app.images import service
from app.rate_limit import sensitive_limit

router = APIRouter(tags=["images"])
Db = Annotated[DbSession, Depends(get_db)]


class ImageIn(CamelModel):
    # The photo as base64 text, in the same JSON as everything else (5 MB → about 6.7 MB of text).
    data: str = Field(min_length=8, max_length=service.MAX_BYTES * 4 // 3 + 8)


class ImageOut(CamelModel):
    id: uuid.UUID
    url: str


class PhotoIn(CamelModel):
    image_id: uuid.UUID | None  # None removes the photo


class PhotoOut(CamelModel):
    photo_url: str | None


@router.post("/images", status_code=201, dependencies=[Depends(sensitive_limit)])
def upload(body: ImageIn, user: CurrentUser, db: Db) -> ImageOut:
    image = service.upload(db, user, body.data)
    return ImageOut(id=image.id, url=service.url_of(image.id) or "")


@router.get("/images/{image_id}", include_in_schema=False)
def read(image_id: uuid.UUID, db: Db) -> Response:
    image = service.read(db, image_id)
    # A photo never changes under its id (a new photo gets a new id), so it can be kept for a year.
    return Response(
        image.data,
        media_type=image.content_type,
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )


@router.put("/profile/photo")
def set_my_photo(body: PhotoIn, user: CurrentUser, db: Db) -> PhotoOut:
    return PhotoOut(photo_url=service.set_user_photo(db, user, body.image_id))


@router.put("/buildings/{building_id}/photo")
def set_building_photo(building_id: uuid.UUID, body: PhotoIn, user: CurrentUser, db: Db) -> PhotoOut:
    return PhotoOut(photo_url=service.set_building_photo(db, user, building_id, body.image_id))
