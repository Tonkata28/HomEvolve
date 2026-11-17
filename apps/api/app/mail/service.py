"""Sends e-mail over SMTP (Mailpit locally).

In tests nothing leaves the process: messages are collected in `outbox`.
Production needs a provider with an HTTPS API, because the hosting blocks outgoing SMTP
on its free plan; that sender is added when the provider is chosen.
"""

import logging
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage

from app.config import get_settings

logger = logging.getLogger("homevolve.mail")


@dataclass
class OutgoingMail:
    to: str
    subject: str
    text: str
    html: str


class MailService:
    def __init__(self) -> None:
        # Messages captured during automated tests.
        self.outbox: list[OutgoingMail] = []

    def send(self, mail: OutgoingMail, *, strict: bool = False) -> None:
        settings = get_settings()
        if settings.app_env == "test":
            self.outbox.append(mail)
            return

        message = EmailMessage()
        message["From"] = settings.mail_from
        message["To"] = mail.to
        message["Subject"] = mail.subject
        message.set_content(mail.text)
        message.add_alternative(mail.html, subtype="html")

        try:
            if settings.smtp_port == 465:
                server: smtplib.SMTP = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=10)
            else:
                server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10)
            with server:
                if settings.smtp_user:
                    server.starttls()
                    server.login(settings.smtp_user, settings.smtp_password)
                server.send_message(message)
        except (OSError, smtplib.SMTPException) as error:
            if strict and settings.app_env == "production":
                raise
            # A mail outage must not reveal anything to the caller or break registration;
            # the person can ask for the message again.
            logger.error('Could not send "%s": %s', mail.subject, error)
            if settings.app_env == "development":
                # No mail catcher running locally: print the message so the link or code is usable.
                logger.warning("Mail to %s (not sent):\n%s", mail.to, mail.text)


mail_service = MailService()


def get_mail() -> MailService:
    """FastAPI dependency; tests read `mail_service.outbox`."""
    return mail_service
