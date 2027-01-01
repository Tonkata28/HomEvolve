"""The built web app is served next to the API (Heroku: one server for both)."""

import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import rate_limit
from app.web import WEB_CSP, install_web_app


@pytest.fixture
def web(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>app</html>", encoding="utf-8")
    (dist / "assets" / "main-abc123.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("do not serve", encoding="utf-8")
    app = FastAPI()

    @app.get("/api/ping")
    def ping():
        return {"ok": True}

    install_web_app(app, str(dist))
    return TestClient(app)


def test_api_routes_still_win(web):
    assert web.get("/api/ping").json() == {"ok": True}


def test_unknown_api_address_is_json_404_not_the_page(web):
    response = web.get("/api/nothing-here")
    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"


def test_browser_routes_get_index_html(web):
    for path in ("/", "/join", "/profile/settings"):
        response = web.get(path)
        assert response.status_code == 200
        assert response.text == "<html>app</html>"
        assert response.headers["cache-control"] == "no-cache"


def test_hashed_assets_are_cached_for_a_year(web):
    response = web.get("/assets/main-abc123.js")
    assert response.text == "console.log(1)"
    assert "immutable" in response.headers["cache-control"]


def test_files_outside_dist_are_never_served(web):
    for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/assets/..%2f..%2fsecret.txt"):
        assert "do not serve" not in web.get(path).text


def test_without_a_build_nothing_is_added():
    app = FastAPI()
    install_web_app(app, "")
    assert len(app.routes) == len(FastAPI().routes)


def test_missing_index_stops_the_start(tmp_path):
    with pytest.raises(RuntimeError):
        install_web_app(FastAPI(), str(tmp_path))


def test_rate_limit_uses_the_address_heroku_adds(monkeypatch):
    # The client can put anything at the start of X-Forwarded-For; Heroku appends the real one.
    monkeypatch.setattr(rate_limit, "get_settings", lambda: SimpleNamespace(app_env="production"))
    request = SimpleNamespace(
        headers={"x-forwarded-for": "1.2.3.4, 203.0.113.9"}, client=SimpleNamespace(host="10.0.0.1")
    )
    assert rate_limit.client_address(request) == "203.0.113.9"


def test_rate_limit_ignores_the_header_outside_production(monkeypatch):
    monkeypatch.setattr(rate_limit, "get_settings", lambda: SimpleNamespace(app_env="development"))
    request = SimpleNamespace(headers={"x-forwarded-for": "1.2.3.4"}, client=SimpleNamespace(host="10.0.0.1"))
    assert rate_limit.client_address(request) == "10.0.0.1"


@pytest.fixture
def production_app(monkeypatch):
    from app.config import get_settings
    from app.main import create_app

    monkeypatch.setenv("APP_ENV", "production")
    get_settings.cache_clear()
    try:
        yield TestClient(create_app(), base_url="http://homevolve.example")
    finally:
        get_settings.cache_clear()


def test_plain_http_is_sent_to_https_in_production(production_app):
    response = production_app.get(
        "/login?next=1", headers={"x-forwarded-proto": "http"}, follow_redirects=False
    )
    assert response.status_code == 308  # keeps the method: a POST stays a POST
    assert response.headers["location"] == "https://homevolve.example/login?next=1"
    assert "max-age" in response.headers["strict-transport-security"]


def test_https_requests_are_not_redirected(production_app):
    response = production_app.get(
        "/api/nothing-here", headers={"x-forwarded-proto": "https"}, follow_redirects=False
    )
    assert response.status_code == 404


@pytest.mark.parametrize("tokens", ["valid", "forged", "expired", "missing_claims"])
def test_general_limits_use_only_verified_users(monkeypatch, tokens):
    import time
    import uuid

    import jwt

    from app.errors import ApiError

    secret = "rate-limit-test-secret-for-signature-verification"
    monkeypatch.setattr(
        rate_limit, "get_settings", lambda: SimpleNamespace(app_env="production", jwt_secret=secret)
    )
    ids = [str(uuid.uuid4()), str(uuid.uuid4())]

    def request(subject, session=None):
        payload = {"sub": subject, "sid": session or str(uuid.uuid4()), "exp": time.time() + 60}
        if tokens == "expired":
            payload["exp"] = time.time() - 1
        elif tokens == "missing_claims":
            del payload["exp"]
        token = jwt.encode(
            payload,
            "wrong-secret-long-enough-for-sha256-tests" if tokens == "forged" else secret,
            algorithm="HS256",
        )
        return SimpleNamespace(
            headers={"authorization": "Bearer " + token}, client=SimpleNamespace(host="same-wifi")
        )

    a, b = request(ids[0]), request(ids[1])
    for _ in range(120):
        rate_limit.check(a, "default", 120)
    with pytest.raises(ApiError) as limited:
        rate_limit.check(a, "default", 120)
    assert limited.value.status == 429
    if tokens == "valid":
        # A different account on the same Wi-Fi retains its own full budget.
        for _ in range(120):
            rate_limit.check(b, "default", 120)
        # Refreshing or signing in again must not create a new budget for the same user.
        with pytest.raises(ApiError):
            rate_limit.check(request(ids[0]), "default", 120)
    else:
        # Forged/expired tokens cannot create arbitrary buckets to bypass IP protection.
        with pytest.raises(ApiError):
            rate_limit.check(b, "default", 120)


def test_sensitive_limits_remain_shared_per_ip(monkeypatch):
    import time
    import uuid

    import jwt

    from app.errors import ApiError

    secret = "rate-limit-test-secret-for-signature-verification"
    monkeypatch.setattr(
        rate_limit, "get_settings", lambda: SimpleNamespace(app_env="production", jwt_secret=secret)
    )
    for _ in range(10):
        token = jwt.encode(
            {"sub": str(uuid.uuid4()), "sid": str(uuid.uuid4()), "exp": time.time() + 60},
            secret,
            algorithm="HS256",
        )
        request = SimpleNamespace(
            headers={"authorization": "Bearer " + token},
            client=SimpleNamespace(host="same-wifi"),
            url=SimpleNamespace(path="/api/auth/login"),
        )
        rate_limit.sensitive_limit(request)
    with pytest.raises(ApiError) as limited:
        rate_limit.sensitive_limit(request)
    assert limited.value.status == 429


def test_the_page_has_no_inline_scripts():
    """WEB_CSP blocks them without a word: the dark theme once flashed white because of one."""
    page = (Path(__file__).parents[2] / "mobile" / "index.html").read_text(encoding="utf-8")
    scripts = re.findall(r"<script\b([^>]*)>(.*?)</script>", page, re.S)
    assert scripts and all("src=" in attributes and not body.strip() for attributes, body in scripts)
    assert "'unsafe-inline'" not in next(p for p in WEB_CSP.split("; ") if p.startswith("script-src"))
