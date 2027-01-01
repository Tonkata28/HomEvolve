"""„Покана за входа“: only the manager gets the QR code, and it leads to the join link."""

from app.buildings.invite_poster import join_link
from tests.test_cash import b  # noqa: F401


def test_the_manager_gets_the_code_and_the_poster(client, b):  # noqa: F811
    base = f"/api/condominiums/{b['condo']}"
    svg = client.get(f"{base}/invite-qr.svg", headers=b["manager"])
    assert svg.status_code == 200 and b"<svg" in svg.content
    assert svg.headers["content-type"].startswith("image/svg+xml")
    poster = client.get(f"{base}/invite-poster.pdf", headers=b["manager"])
    assert poster.status_code == 200 and poster.content.startswith(b"%PDF")
    for path in ("invite-qr.svg", "invite-poster.pdf"):
        assert client.get(f"{base}/{path}", headers=b["owner"]).status_code == 404
        assert client.get(f"{base}/{path}").status_code == 401


def test_the_link_is_the_one_the_app_shares():
    assert join_link("IZGREV55") == "http://localhost:5173/join?code=IZGREV55"
