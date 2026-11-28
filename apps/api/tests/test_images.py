"""Profile photos of buildings and people: JPEG/PNG only (by the first bytes), 5 MB, owner-checked."""

import base64

from tests.test_units import b  # noqa: F401

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64


def upload(client, headers, raw: bytes):
    return client.post("/api/images", json={"data": base64.b64encode(raw).decode()}, headers=headers)


def test_my_profile_photo(client, b):  # noqa: F811
    image = upload(client, b["georgi"], JPEG).json()
    assert image["url"] == f"/images/{image['id']}"
    set_ = client.put("/api/profile/photo", json={"imageId": image["id"]}, headers=b["georgi"])
    assert set_.json()["photoUrl"] == image["url"]
    assert client.get("/api/profile", headers=b["georgi"]).json()["photoUrl"] == image["url"]
    # Served with its real type and cached for a year (a new photo gets a new address).
    served = client.get(f"/api{image['url']}")
    assert served.content == JPEG and served.headers["content-type"] == "image/jpeg"
    assert "immutable" in served.headers["cache-control"]
    # Neighbours see it on the contact card.
    contacts = client.get(f"/api/buildings/{b['building']}/contacts", headers=b["elena"]).json()
    assert next(c for c in contacts if c["fullName"] == "Георги Петров")["photoUrl"] == image["url"]
    # Removing it.
    assert (
        client.put("/api/profile/photo", json={"imageId": None}, headers=b["georgi"]).json()["photoUrl"]
        is None
    )


def test_only_real_images_up_to_5_mb(client, b):  # noqa: F811
    assert upload(client, b["georgi"], b"%PDF-1.4 not an image").status_code == 400
    assert upload(client, b["georgi"], b"GIF89a" + b"\x00" * 10).status_code == 400
    assert upload(client, b["georgi"], PNG).status_code == 201
    too_big = b"\x89PNG" + b"\x00" * (5 * 1024 * 1024)
    assert upload(client, b["georgi"], too_big).status_code in (400, 422)


def test_someone_elses_photo_cannot_become_mine(client, b):  # noqa: F811
    image = upload(client, b["georgi"], PNG).json()
    assert (
        client.put("/api/profile/photo", json={"imageId": image["id"]}, headers=b["elena"]).status_code == 400
    )


def test_only_the_manager_changes_the_building_photo(client, b):  # noqa: F811
    url = f"/api/buildings/{b['building']}/photo"
    mine = upload(client, b["maria"], PNG).json()
    assert client.put(url, json={"imageId": mine["id"]}, headers=b["maria"]).json()["photoUrl"] == mine["url"]
    about = client.get(f"/api/buildings/{b['building']}/about", headers=b["georgi"]).json()
    assert about["photoUrl"] == mine["url"] and about["canManage"] is False
    owner_photo = upload(client, b["georgi"], PNG).json()
    assert client.put(url, json={"imageId": owner_photo["id"]}, headers=b["georgi"]).status_code == 403
    assert client.put(url, json={"imageId": None}, headers=b["stranger"]).status_code == 404


def test_a_day_has_a_cap_on_uploads(client, b):  # noqa: F811
    """Photos live in the database; one account must not be able to fill it."""
    for _ in range(20):
        assert upload(client, b["georgi"], PNG).status_code == 201
    assert upload(client, b["georgi"], PNG).status_code == 429
    # Somebody else is not affected.
    assert upload(client, b["elena"], PNG).status_code == 201


def test_old_unused_uploads_are_removed_on_the_next_upload(client, db, b):  # noqa: F811
    from datetime import timedelta

    from app.db import utcnow
    from app.images.models import Image

    used = upload(client, b["georgi"], JPEG).json()["id"]
    client.put("/api/profile/photo", json={"imageId": used}, headers=b["georgi"])
    unused = upload(client, b["georgi"], PNG).json()["id"]
    for image in db.query(Image).all():
        image.created_at = utcnow() - timedelta(days=2)
    db.commit()

    upload(client, b["georgi"], PNG)
    db.expire_all()
    ids = {str(i.id) for i in db.query(Image).all()}
    assert used in ids  # still the profile photo
    assert unused not in ids  # nobody's photo for two days
