"""„Услуги“: services by region, neighbours' recommendations, checked firms and Google Maps."""

import json

import pytest

from app.auth import sessions
from app.buildings.models import Building, ManagementMode
from app.buildings.setup import find_unit
from app.config import get_settings
from app.providers import google
from app.providers.categories import SEARCH
from app.providers.regions import _AMBIGUOUS_EXTRA, REGIONS, normalize, region_of
from app.seed import create_building, demo_user, make_manager, make_owner, three_per_floor


def bearer(db, user):
    return {"Authorization": "Bearer " + sessions.create_session(db, user, None).access_token}


def _building(db, name, city, code):
    condos = create_building(
        db,
        name=name,
        address="ул. Услуги 1",
        city=city,
        mode=ManagementMode.TOGETHER,
        entrances={"А": three_per_floor(2)},
        codes={"*": code},
    )
    return condos["А"]


@pytest.fixture
def s(db):
    """Пловдив: Мария manages, Георги owns ап. 2. Карлово (same region) and Варна; and a village."""
    plovdiv = _building(db, "Пловдив", "гр. Пловдив", "SERVPDV1")
    karlovo = _building(db, "Карлово", "Карлово", "SERVPDV2")
    varna = _building(db, "Варна", "Варна", "SERVVAR1")
    village = _building(db, "Село", "Село Непознато", "SERVXXX1")
    people = {
        "maria": demo_user(db, "maria.srv@example.com", "Мария Иванова"),
        "georgi": demo_user(db, "georgi.srv@example.com", "Георги Петров"),
        "karlo": demo_user(db, "karlo.srv@example.com", "Карло Карлов"),
        "varna": demo_user(db, "varna.srv@example.com", "Весела Тодорова"),
        "selo": demo_user(db, "village.srv@example.com", "Селски Управител"),
        "stranger": demo_user(db, "stranger.srv@example.com", "Външен Човек"),
    }
    make_manager(db, people["maria"], plovdiv)
    make_owner(db, people["georgi"], find_unit(db, plovdiv, "А", "2"))
    make_manager(db, people["karlo"], karlovo)
    make_manager(db, people["varna"], varna)
    make_manager(db, people["selo"], village)
    db.commit()
    data = {name: bearer(db, user) for name, user in people.items()}
    data |= {
        "b_plovdiv": str(plovdiv.building_id),
        "b_karlovo": str(karlovo.building_id),
        "b_varna": str(varna.building_id),
        "b_village": str(village.building_id),
    }
    return data


def test_region_comes_from_the_town(db, s):
    assert region_of("гр. Стара  Загора") == "SZR"
    assert region_of("София") == "SOF"
    assert region_of("Бяла") is None  # in Варна and in Русе: the manager picks
    assert db.get(Building, s["b_plovdiv"]).region == "PDV"
    assert db.get(Building, s["b_village"]).region is None


def test_home_and_region_picker(client, s):
    home = client.get(f"/api/buildings/{s['b_plovdiv']}/services", headers=s["georgi"]).json()
    assert home["region"] == "PDV" and home["regionName"] == "Пловдив"
    assert home["canSetRegion"] is False

    village = client.get(f"/api/buildings/{s['b_village']}/services", headers=s["selo"]).json()
    assert village["region"] is None and village["canSetRegion"] is True
    assert (
        client.put(
            f"/api/buildings/{s['b_village']}/region", json={"region": "XXX"}, headers=s["selo"]
        ).status_code
        == 400
    )
    changed = client.put(f"/api/buildings/{s['b_village']}/region", json={"region": "LOV"}, headers=s["selo"])
    assert changed.json()["regionName"] == "Ловеч"
    # Only a manager of that building.
    assert (
        client.put(
            f"/api/buildings/{s['b_plovdiv']}/region", json={"region": "LOV"}, headers=s["georgi"]
        ).status_code
        == 403
    )
    # Someone outside learns nothing.
    assert client.get(f"/api/buildings/{s['b_plovdiv']}/services", headers=s["stranger"]).status_code == 404
    places = client.get("/api/places").json()
    assert len(places["regions"]) == 28
    assert {"name": "Карлово", "region": "PDV"} in places["towns"]


def test_recommendation_is_seen_in_the_whole_region(client, s):
    url = f"/api/buildings/{s['b_plovdiv']}/services/PLUMBING"
    body = {
        "name": "Иван ВиК",
        "phone": "0888 123 456",
        "note": "Идва в събота",
        "rating": 5,
        "comment": "Бърз",
    }
    made = client.post(f"{url}/recommendations", json=body, headers=s["georgi"])
    assert made.status_code == 201, made.text
    provider = made.json()
    assert provider["phone"] == "0888123456" and provider["rating"] == 5 and provider["fromMyBuilding"]
    assert provider["reviews"][0]["authorName"] == "Георги П."

    # Карлово is in the same region; Варна is not.
    karlovo = client.get(f"/api/buildings/{s['b_karlovo']}/services/PLUMBING", headers=s["karlo"]).json()
    assert [p["name"] for p in karlovo] == ["Иван ВиК"] and not karlovo[0]["fromMyBuilding"]
    assert client.get(f"/api/buildings/{s['b_varna']}/services/PLUMBING", headers=s["varna"]).json() == []
    home = client.get(f"/api/buildings/{s['b_karlovo']}/services", headers=s["karlo"]).json()
    assert home["counts"] == {"PLUMBING": 1}

    # The same phone from Карлово adds stars to the same entry.
    again = client.post(
        f"/api/buildings/{s['b_karlovo']}/services/PLUMBING/recommendations",
        json={**body, "name": "Иван", "rating": 3},
        headers=s["karlo"],
    ).json()
    assert again["id"] == provider["id"] and again["rating"] == 4.0 and again["ratingCount"] == 2

    # A second review by the same person replaces the first.
    review = client.post(
        f"/api/buildings/{s['b_plovdiv']}/service-providers/{provider['id']}/reviews",
        json={"rating": 1, "comment": "Не дойде"},
        headers=s["georgi"],
    ).json()
    assert review["ratingCount"] == 2 and review["rating"] == 2.0
    # Not from a building in another region.
    assert (
        client.post(
            f"/api/buildings/{s['b_varna']}/service-providers/{provider['id']}/reviews",
            json={"rating": 5},
            headers=s["varna"],
        ).status_code
        == 404
    )

    # Only the one who recommended takes it down.
    assert client.delete(f"/api/service-providers/{provider['id']}", headers=s["karlo"]).status_code == 403
    assert client.delete(f"/api/service-providers/{provider['id']}", headers=s["georgi"]).status_code == 204
    assert client.get(url, headers=s["georgi"]).json() == []


def test_recommendation_needs_a_region_and_valid_data(client, s):
    url = f"/api/buildings/{s['b_village']}/services/CLEANING/recommendations"
    body = {"name": "Чисто", "phone": "0888123456", "rating": 4}
    assert client.post(url, json=body, headers=s["selo"]).json()["fields"] == {
        "region": "Първо управителят трябва да избере областта на сградата"
    }
    url = f"/api/buildings/{s['b_plovdiv']}/services/CLEANING/recommendations"
    assert client.post(url, json={**body, "rating": 6}, headers=s["georgi"]).status_code == 400
    assert client.post(url, json={**body, "phone": "abc"}, headers=s["georgi"]).status_code == 400
    assert (
        client.get(f"/api/buildings/{s['b_plovdiv']}/services/NOPE", headers=s["georgi"]).status_code == 400
    )


def test_google_without_a_key_shows_samples(client, s):
    found = client.get(
        f"/api/buildings/{s['b_plovdiv']}/services/PLUMBING/google", headers=s["georgi"]
    ).json()
    assert found["status"] == "SAMPLE" and len(found["places"]) == 3
    assert "гр. Пловдив" in found["places"][0]["address"]
    assert (
        client.get(
            f"/api/buildings/{s['b_plovdiv']}/services/PLUMBING/google", headers=s["stranger"]
        ).status_code
        == 404
    )


def test_google_with_a_key(client, s, monkeypatch):
    from pydantic import SecretStr

    monkeypatch.setattr(get_settings(), "google_places_api_key", SecretStr("key"))
    google._used.clear()
    asked = {}

    class Answer:
        def __init__(self, data):
            self.data = data

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(self.data).encode()

    def fake_urlopen(request, timeout):
        asked["body"] = json.loads(request.data)
        asked["key"] = request.headers["X-goog-api-key"]
        return Answer(
            {
                "places": [
                    {
                        "id": "abc",
                        "displayName": {"text": "ВиК Експрес"},
                        "formattedAddress": "ж.к. ЦентърРайон Централен, ул. Главна 1, Пловдив",
                        "nationalPhoneNumber": "032 000 000",
                        "rating": 4.7,
                        "userRatingCount": 31,
                        "googleMapsUri": "https://maps.google.com/?cid=1",
                    },
                    {
                        "id": "closed",
                        "displayName": {"text": "Затворена"},
                        "businessStatus": "CLOSED_PERMANENTLY",
                    },
                ]
            }
        )

    monkeypatch.setattr(google.urllib.request, "urlopen", fake_urlopen)
    found = client.get(
        f"/api/buildings/{s['b_plovdiv']}/services/PLUMBING/google", headers=s["georgi"]
    ).json()
    assert found["status"] == "OK"
    assert [p["name"] for p in found["places"]] == ["ВиК Експрес"]
    assert found["places"][0]["address"] == "ж.к. Център, Район Централен, ул. Главна 1, Пловдив"
    assert asked["key"] == "key"
    assert asked["body"]["textQuery"] == "ВиК услуги водопроводчик в гр. Пловдив"
    assert asked["body"]["regionCode"] == "BG"

    def broken(request, timeout):
        raise TimeoutError

    monkeypatch.setattr(google.urllib.request, "urlopen", broken)
    found = client.get(
        f"/api/buildings/{s['b_plovdiv']}/services/PLUMBING/google", headers=s["georgi"]
    ).json()
    assert found == {"status": "ERROR", "places": []}


def test_a_firm_from_google_opens_with_its_details(client, s, monkeypatch):
    url = f"/api/buildings/{s['b_plovdiv']}/google-places"
    # Without a key: the sample firms open too, marked as samples.
    sample = client.get(f"{url}/sample-1", headers=s["georgi"]).json()
    assert sample["status"] == "SAMPLE" and sample["hours"] and sample["reviews"]
    assert client.get(f"{url}/sample-9", headers=s["georgi"]).status_code == 404
    assert client.get(f"{url}/bad%20id", headers=s["georgi"]).status_code == 404
    assert client.get(f"{url}/sample-1", headers=s["stranger"]).status_code == 404

    from pydantic import SecretStr

    monkeypatch.setattr(get_settings(), "google_places_api_key", SecretStr("key"))
    google._used.clear()
    asked = {}

    class Answer:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(
                {
                    "id": "abc",
                    "displayName": {"text": "ВиК Експрес"},
                    "primaryTypeDisplayName": {"text": "Водопроводчик"},
                    "formattedAddress": "ул. Главна 1, Пловдив",
                    "nationalPhoneNumber": "032 000 000",
                    "websiteUri": "https://vik.example.com",
                    "googleMapsUri": "https://maps.google.com/?cid=1",
                    "rating": 4.7,
                    "userRatingCount": 31,
                    "currentOpeningHours": {
                        "openNow": True,
                        "weekdayDescriptions": ["понеделник: 08:00 – 18:00"],
                    },
                    "reviews": [
                        {
                            "rating": 5,
                            "text": {"text": "Дойдоха за час"},
                            "relativePublishTimeDescription": "преди месец",
                            "authorAttribution": {
                                "displayName": "Иван",
                                "uri": "https://maps.google.com/u/1",
                            },
                        }
                    ],
                }
            ).encode()

    def fake_urlopen(request, timeout):
        asked["url"] = request.full_url
        asked["fields"] = request.headers["X-goog-fieldmask"]
        return Answer()

    monkeypatch.setattr(google.urllib.request, "urlopen", fake_urlopen)
    found = client.get(f"{url}/abc", headers=s["georgi"]).json()
    assert asked["url"].startswith("https://places.googleapis.com/v1/places/abc?languageCode=bg")
    assert "reviews" in asked["fields"]
    assert found["status"] == "OK" and found["name"] == "ВиК Експрес" and found["kind"] == "Водопроводчик"
    assert found["openNow"] is True and found["hours"] == ["понеделник: 08:00 – 18:00"]
    assert found["reviews"] == [
        {
            "authorName": "Иван",
            "authorUrl": "https://maps.google.com/u/1",
            "rating": 5,
            "text": "Дойдоха за час",
            "when": "преди месец",
        }
    ]


def test_google_stops_for_the_day_at_the_limit(client, s, monkeypatch):
    from pydantic import SecretStr

    monkeypatch.setattr(get_settings(), "google_places_api_key", SecretStr("key"))
    monkeypatch.setattr(get_settings(), "google_places_daily_limit", 1)
    google._used.clear()
    calls = []

    class Answer:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return self.body

    def fake_urlopen(request, timeout):
        calls.append(request.full_url)
        answer = Answer()
        answer.body = b'{"places": []}' if request.data else '{"displayName": {"text": "ВиК"}}'.encode()
        return answer

    monkeypatch.setattr(google.urllib.request, "urlopen", fake_urlopen)
    url = f"/api/buildings/{s['b_plovdiv']}/services"
    assert client.get(f"{url}/PLUMBING/google", headers=s["georgi"]).json()["status"] == "OK"
    assert client.get(f"{url}/WELDING/google", headers=s["georgi"]).json() == {
        "status": "LIMIT",
        "places": [],
    }
    # Opening a firm has its own share for the day.
    details = f"/api/buildings/{s['b_plovdiv']}/google-places"
    assert client.get(f"{details}/abc", headers=s["georgi"]).json()["status"] == "OK"
    assert client.get(f"{details}/abc", headers=s["georgi"]).json()["status"] == "LIMIT"
    assert len(calls) == 2
    google._used.clear()


@pytest.mark.parametrize(
    ("raw", "shown"),
    [
        ("ж.к. ЦентърРайон Централен, 4000 Пловдив", "ж.к. Център, Район Централен, 4000 Пловдив"),
        ("кв. КършиякаРайон Северен, Пловдив", "кв. Кършияка, Район Северен, Пловдив"),
        ("бул. Марица 154АСеверен, 4002 Пловдив", "бул. Марица 154А, Северен, 4002 Пловдив"),
        ("ул. „Иван Вазов“ 12А, 4000 Пловдив", "ул. „Иван Вазов“ 12А, 4000 Пловдив"),
        ("ж.к. Христо Ботев - ЮгЮжен, 4004 Пловдив", "ж.к. Христо Ботев - Юг, Южен, 4004 Пловдив"),
        ("Каменица 1Район Централен", "Каменица 1, Район Централен"),
        ("LevskiPrimorski, 9010 Варна", "Levski, Primorski, 9010 Варна"),
        ("McDonald Street", "McDonald Street"),
        ("жк Тракия 250, вх А, Ет. 1 Ап 3", "жк Тракия 250, вх А, Ет. 1 Ап 3"),
        ("ВиК услуги, бл. 12АБ, МОЛ Варна", "ВиК услуги, бл. 12АБ, МОЛ Варна"),
        ("ул. Главна 1\nПловдив", "ул. Главна 1, Пловдив"),
        ("  ул.   Главна   1 ", "ул. Главна 1"),
        ("", None),
        (None, None),
        (42, None),
    ],
)
def test_google_addresses_are_readable(raw, shown):
    assert google._address(raw) == shown


def test_google_postal_address_comes_first():
    glued = "Каменица 1Район Централен, ул. „Доктор Владо“ 30, 4000 Пловдив"
    postal = {"addressLines": ["ул. „Доктор Владо“ 30"], "postalCode": "4000", "locality": "Пловдив"}
    place = google._place(
        {"displayName": {"text": "Фирма"}, "formattedAddress": glued, "postalAddress": postal}
    )
    assert place.address == "ул. „Доктор Владо“ 30, 4000 Пловдив"
    # Without lines Google's formatted address is used, tidied.
    place = google._place({"displayName": {"text": "Фирма"}, "formattedAddress": glued, "postalAddress": {}})
    assert place.address == "Каменица 1, Район Централен, ул. „Доктор Владо“ 30, 4000 Пловдив"
    assert (
        google._postal({"addressLines": ["жк Тракия 250"], "locality": "Пловдив"}) == "жк Тракия 250, Пловдив"
    )
    assert google._postal("nope") is None
    # A quarter or district left alone in a line is dropped.
    leftover = {
        "addressLines": ["Център, Район, ул. „Райко Даскалов“ 53"],
        "postalCode": "4000",
        "locality": "Пловдив",
    }
    assert google._postal(leftover) == "ул. „Райко Даскалов“ 53, 4000 Пловдив"


def test_google_firms_from_other_towns_are_left_out():
    assert google._near({"locality": "Варна"}, "гр. Варна")
    assert google._near({"locality": "Аксаково"}, "Варна")  # same region
    assert not google._near({"locality": "София"}, "Варна")  # "ул. „Варна“, София"
    assert google._near({}, "Варна") and google._near(None, "Варна")  # nothing to go by
    assert google._near({"locality": "Първенец"}, "Пловдив")  # a village not in our list stays
    assert google._near({"locality": "Пловдив"}, "Село Непознато")  # the building's region is unknown
    assert "postalAddress" in google.FIELDS and "postalAddress" in google.DETAIL_FIELDS


def test_every_category_searches_and_lists(client, s):
    assert len(SEARCH) == 32
    for category, query in SEARCH.items():
        assert query.strip(), category
        found = client.get(f"/api/buildings/{s['b_plovdiv']}/services/{category}/google", headers=s["georgi"])
        assert found.status_code == 200 and found.json()["status"] == "SAMPLE", category
        listed = client.get(f"/api/buildings/{s['b_plovdiv']}/services/{category}", headers=s["georgi"])
        assert listed.status_code == 200 and listed.json() == [], category


def test_every_town_belongs_to_its_region():
    assert len(REGIONS) == 28
    seen: dict[str, set[str]] = {}
    for code, (name, towns) in REGIONS.items():
        assert name and towns, code
        for town in towns:
            seen.setdefault(normalize(town), set()).add(code)
    for town, codes in _AMBIGUOUS_EXTRA.items():
        seen.setdefault(town, set()).update(codes)
    for town, codes in seen.items():
        assert region_of(town) == (next(iter(codes)) if len(codes) == 1 else None), town
    for spelled in ("гр. Пловдив", "гр.Пловдив", "град Пловдив", "ГР. ПЛОВДИВ", " пловдив ", "Пловдив,"):
        assert region_of(spelled) == "PDV", spelled
    assert region_of("с. Брестник") == region_of("село Брестник")
    # A town whose name starts like a prefix keeps it.
    assert normalize("Грамада") == "грамада" and normalize("Селановци") == "селановци"
    assert region_of("") is None


def test_services_need_a_signed_in_member(client, s):
    b = s["b_plovdiv"]
    for method, url in [
        ("get", f"/api/buildings/{b}/services"),
        ("put", f"/api/buildings/{b}/region"),
        ("get", f"/api/buildings/{b}/services/PLUMBING"),
        ("get", f"/api/buildings/{b}/services/PLUMBING/google"),
        ("get", f"/api/buildings/{b}/google-places/sample-1"),
        ("post", f"/api/buildings/{b}/services/PLUMBING/recommendations"),
    ]:
        kwargs = {"json": {}} if method in ("put", "post") else {}
        assert getattr(client, method)(url, **kwargs).status_code == 401, url
        assert getattr(client, method)(url, headers=s["stranger"], **kwargs).status_code in (400, 404), url


def test_google_trouble_is_shown_not_thrown(client, s, monkeypatch):
    import urllib.error

    from pydantic import SecretStr

    monkeypatch.setattr(get_settings(), "google_places_api_key", SecretStr("key"))
    url = f"/api/buildings/{s['b_plovdiv']}/services/PLUMBING/google"
    details = f"/api/buildings/{s['b_plovdiv']}/google-places/abc"

    class Answer:
        def __init__(self, body):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return self.body

    def answering(body):
        return lambda request, timeout: Answer(body)

    def failing(code):
        def fail(request, timeout):
            raise urllib.error.HTTPError(request.full_url, code, "no", {}, None)

        return fail

    cases = [
        (answering(b"{}"), "OK", "NOT_FOUND"),  # nothing found; a firm with no name is not shown
        (answering(b"[]"), "ERROR", "ERROR"),
        (answering(b"not json"), "ERROR", "ERROR"),
        (failing(403), "ERROR", "ERROR"),
        (failing(429), "ERROR", "ERROR"),
        (failing(404), "ERROR", "NOT_FOUND"),
    ]
    for fake, search_status, details_status in cases:
        google._used.clear()
        monkeypatch.setattr(google.urllib.request, "urlopen", fake)
        found = client.get(url, headers=s["georgi"])
        assert found.status_code == 200 and found.json() == {"status": search_status, "places": []}
        opened = client.get(details, headers=s["georgi"])
        if details_status == "NOT_FOUND":
            assert opened.status_code == 404
        else:
            assert opened.status_code == 200 and opened.json()["status"] == details_status, opened.text
