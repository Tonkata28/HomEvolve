"""Firms from Google Maps: Places API (New), Text Search, asked for each time a list is opened.

Nothing of the answer is stored: Google's terms allow keeping only the place id. The app shows
"Данни от Google Maps" under the list and each firm opens on Google Maps.

Without a key, development and tests get sample firms marked as such; production gets none.
"""

import json
import logging
import re
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from app.config import get_settings
from app.providers.regions import normalize, region_of

URL = "https://places.googleapis.com/v1/places:searchText"
DETAILS_URL = "https://places.googleapis.com/v1/places/"
DETAIL_FIELDS = ",".join(
    (
        "id",
        "displayName",
        "primaryTypeDisplayName",
        "editorialSummary",
        "formattedAddress",
        "postalAddress",
        "nationalPhoneNumber",
        "websiteUri",
        "googleMapsUri",
        "rating",
        "userRatingCount",
        "currentOpeningHours",
        "regularOpeningHours",
        "reviews",
    )
)
FIELDS = ",".join(
    f"places.{f}"
    for f in (
        "id",
        "displayName",
        "formattedAddress",
        "postalAddress",
        "nationalPhoneNumber",
        "rating",
        "userRatingCount",
        "googleMapsUri",
        "websiteUri",
        "businessStatus",
    )
)
PAGE_SIZE = 20
TIMEOUT = 8.0

logger = logging.getLogger("homevolve")


_used: dict[tuple[str, str], int] = {}  # (kind, day) → calls to Google that day
_lock = threading.Lock()


def _within_daily_limit(kind: str) -> bool:
    """Counts one call to Google; False once today's share is used (one process on Heroku)."""
    day = datetime.now(ZoneInfo("Europe/Sofia")).date().isoformat()
    with _lock:
        for key in [k for k in _used if k[1] != day]:
            del _used[key]
        used = _used.get((kind, day), 0)
        if used >= get_settings().google_places_daily_limit:
            return False
        _used[(kind, day)] = used + 1
        return True


@dataclass
class Place:
    id: str
    name: str
    address: str | None
    phone: str | None
    rating: float | None
    rating_count: int
    maps_url: str | None
    website: str | None


@dataclass
class Result:
    status: str  # "OK" | "SAMPLE" (no key, not production) | "OFF" (no key) | "ERROR" | "LIMIT"
    places: list[Place]


@dataclass
class Review:
    author_name: str
    author_url: str | None
    rating: int
    text: str
    when: str | None


@dataclass
class Details:
    place: Place
    kind: str | None
    summary: str | None
    open_now: bool | None
    hours: list[str]
    reviews: list[Review]


def search(query: str, town: str) -> Result:
    key = get_settings().google_places_api_key.get_secret_value()
    if not key:
        if get_settings().app_env == "production":
            return Result("OFF", [])
        return Result("SAMPLE", _samples(town))
    if not _within_daily_limit("search"):
        return Result("LIMIT", [])
    try:
        answer = _ask(key, f"{query} в {town}")
    except (urllib.error.URLError, TimeoutError, ValueError) as error:
        logger.warning("Google Places search failed: %s", error)
        return Result("ERROR", [])
    if not isinstance(answer, dict):
        logger.warning("Google Places search gave an unexpected answer")
        return Result("ERROR", [])
    places = [
        _place(p)
        for p in answer.get("places", [])
        if p.get("businessStatus", "OPERATIONAL") == "OPERATIONAL" and _near(p.get("postalAddress"), town)
    ]
    return Result("OK", [p for p in places if p.name])


def _near(postal: object, town: str) -> bool:
    """Leaves out a firm only when its town is known to be in another region: Google also returns
    firms on a street named after the town ("ул. „Варна“, София"). Villages that are not in our list
    of towns, such as Първенец next to Пловдив, stay."""
    locality = postal.get("locality") if isinstance(postal, dict) else None
    if not isinstance(locality, str) or not locality.strip():
        return True
    if normalize(locality) == normalize(town):
        return True
    theirs, ours = region_of(locality), region_of(town)
    return theirs is None or ours is None or theirs == ours


def details(place_id: str) -> tuple[str, Details | None]:
    """("OK" | "SAMPLE" | "OFF" | "ERROR" | "LIMIT" | "NOT_FOUND", the firm opened)."""
    key = get_settings().google_places_api_key.get_secret_value()
    if not key:
        if get_settings().app_env == "production":
            return "OFF", None
        sample = next((p for p in _samples("") if p.id == place_id), None)
        return ("SAMPLE", _sample_details(sample)) if sample else ("NOT_FOUND", None)
    if not _within_daily_limit("details"):
        return "LIMIT", None
    request = urllib.request.Request(  # noqa: S310 (fixed https URL; the id is checked by the service)
        DETAILS_URL + place_id + "?languageCode=bg&regionCode=BG",
        headers={"X-Goog-Api-Key": key, "X-Goog-FieldMask": DETAIL_FIELDS},
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:  # noqa: S310 (fixed https URL)
            data = json.loads(response.read())
    except urllib.error.HTTPError as error:
        if error.code in (400, 404):
            return "NOT_FOUND", None
        logger.warning("Google Places details failed: %s", error)
        return "ERROR", None
    except (urllib.error.URLError, TimeoutError, ValueError) as error:
        logger.warning("Google Places details failed: %s", error)
        return "ERROR", None
    if not isinstance(data, dict):
        logger.warning("Google Places details gave an unexpected answer")
        return "ERROR", None
    place = _place(data)
    if not place.name:
        return "NOT_FOUND", None
    hours = data.get("currentOpeningHours") or data.get("regularOpeningHours") or {}
    return "OK", Details(
        place=place,
        kind=(data.get("primaryTypeDisplayName") or {}).get("text"),
        summary=(data.get("editorialSummary") or {}).get("text"),
        open_now=hours.get("openNow"),
        hours=[str(line) for line in hours.get("weekdayDescriptions", [])],
        reviews=[
            Review(
                author_name=str((r.get("authorAttribution") or {}).get("displayName", "")),
                author_url=(r.get("authorAttribution") or {}).get("uri"),
                rating=int(r.get("rating") or 0),
                text=str((r.get("text") or r.get("originalText") or {}).get("text", "")),
                when=r.get("relativePublishTimeDescription"),
            )
            for r in data.get("reviews", [])
        ],
    )


def _ask(key: str, text: str) -> dict:
    body = json.dumps(
        {"textQuery": text, "languageCode": "bg", "regionCode": "BG", "pageSize": PAGE_SIZE}
    ).encode()
    request = urllib.request.Request(
        URL,
        data=body,
        method="POST",
        headers={"Content-Type": "application/json", "X-Goog-Api-Key": key, "X-Goog-FieldMask": FIELDS},
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:  # noqa: S310 (fixed https URL)
        return json.loads(response.read())


# Google sometimes joins the parts of a Bulgarian address with no separator:
# "ж.к. ЦентърРайон Централен", "Христо Ботев - ЮгЮжен", "Каменица 1Район Централен",
# "бул. Марица 154АСеверен". A capitalised word straight after a small letter, a number, or a
# house number's letter marks such a seam ("ВиК" and "12А" stay as they are); in Latin,
# "LevskiPrimorski", only between longer words, so that "McDonald" stays whole.
_SEAM = re.compile(
    r"(?<=[а-яё])(?=[А-ЯЁ][а-яё])|(?<=\d)(?=[А-ЯЁ][а-яё]{2})|(?<=\d[А-ЯЁ])(?=[А-ЯЁ][а-яё])"
    r"|(?<=[a-z]{3})(?=[A-Z][a-z]{3})"
)


def _address(text: object) -> str | None:
    if not isinstance(text, str) or not text.strip():
        return None
    parts = (" ".join(_SEAM.sub(", ", line).split()) for line in text.splitlines())
    return ", ".join(part for part in parts if part) or None


def _lines(text: object) -> str | None:
    """One address line, tidied, without a quarter or a district left on its own ("Център, Район")."""
    line = _address(text)
    if not line:
        return None
    parts = [p for p in line.split(", ") if p and not _DISTRICT.match(p)]
    return ", ".join(parts) or None


_DISTRICT = re.compile(r"^(?:район|р-н|ж\.?\s?к\.?|жк|кв\.?|квартал|център|centre|center)$", re.IGNORECASE)


def _postal(postal: object) -> str | None:
    """The street, number and town from Google's postal address, which keeps them apart.

    The formatted address also carries the quarter and district, and for Bulgarian places Google
    often runs those together ("Каменица 1Район Централен"), so it is only the fallback.
    """
    if not isinstance(postal, dict):
        return None
    lines = [line for line in (_lines(x) for x in postal.get("addressLines") or []) if line]
    if not lines:
        return None
    town = " ".join(str(postal.get(k) or "").strip() for k in ("postalCode", "locality")).strip()
    return ", ".join([*lines, town] if town else lines)


def _place(data: dict) -> Place:
    return Place(
        id=str(data.get("id", "")),
        name=str((data.get("displayName") or {}).get("text", "")).strip(),
        address=_postal(data.get("postalAddress")) or _address(data.get("formattedAddress")),
        phone=data.get("nationalPhoneNumber"),
        rating=data.get("rating"),
        rating_count=int(data.get("userRatingCount") or 0),
        maps_url=data.get("googleMapsUri"),
        website=data.get("websiteUri"),
    )


def _sample_details(place: Place) -> Details:
    return Details(
        place=place,
        kind="Примерна фирма",
        summary="Примерни данни: Google Maps още не е свързан.",
        open_now=True,
        hours=[f"{day}: 08:00 – 18:00" for day in ("понеделник", "вторник", "сряда", "четвъртък", "петък")]
        + ["събота: 09:00 – 13:00", "неделя: почивен ден"],
        reviews=[Review("Примерен потребител", None, 5, "Примерен отзив: бързо и чисто.", "преди 2 седмици")],
    )


def _samples(town: str) -> list[Place]:
    return [
        Place(
            f"sample-{i}",
            name,
            f"ул. Примерна {i * 7}" + (f", {town}" if town else ""),
            f"0888 00{i} 00{i}",
            rating,
            count,
            None,
            None,
        )
        for i, (name, rating, count) in enumerate(
            [
                ("Примерна фирма „Майстор“", 4.8, 126),
                ("Примерна фирма „Бързо и чисто“", 4.5, 58),
                ("Примерна фирма „Сигурно“", 4.1, 12),
            ],
            start=1,
        )
    ]
