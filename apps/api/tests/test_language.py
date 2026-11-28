"""The app language is stored per person and the e-mails that follow are written in it."""

import re

from app.mail.service import mail_service
from app.mail.templates import password_changed_mail, verify_email_mail
from tests.conftest import MARIA, register_and_verify


def test_registration_in_english_sends_an_english_link(client):
    assert client.post("/api/auth/register", json={**MARIA, "language": "en"}).status_code == 201
    mail = mail_service.outbox[-1]
    assert mail.subject == "Confirm your email for HomEvolve"
    assert 'lang="en"' in mail.html and "token=" in mail.text
    assert not re.search("[а-яА-Я]", mail.text.replace(MARIA["fullName"], ""))


def test_language_defaults_to_bulgarian_and_can_be_changed(client):
    s = register_and_verify(client)
    h = {"Authorization": "Bearer " + s["accessToken"]}
    assert client.get("/api/profile", headers=h).json()["language"] == "bg"

    assert client.put("/api/profile/language", headers=h, json={"language": "de"}).status_code == 400
    assert client.put("/api/profile/language", headers=h, json={"language": "en"}).status_code == 204
    assert client.get("/api/profile", headers=h).json()["language"] == "en"

    # The next e-mail (a forgotten password) follows the saved language.
    client.post("/api/auth/forgot-password", json={"email": MARIA["email"]})
    assert mail_service.outbox[-1].subject == "Your HomEvolve password code"


def test_unknown_language_falls_back_and_names_are_escaped():
    mail = verify_email_mail("a@example.com", "<b>Ана</b>", "https://x/?token=1", lang="fr")
    assert mail.subject.startswith("Потвърди")
    assert "&lt;b&gt;" in mail.html and "<b>Ана" not in mail.html
    assert password_changed_mail("a@example.com", "en").subject == "Your HomEvolve password was changed"
