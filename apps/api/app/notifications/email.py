"""Important notifications also go out by e-mail, after the transaction that made them commits.

Only what a person must not miss, or must act on: an invitation to a general meeting and its
cancellation, a published protocol, the manager's announcements, unpaid fees, the house book's
deadline, join requests and their answers, and what waits for the manager or the controller.
Chat, reactions, polls and ordinary updates stay in the app.

Each account can switch these e-mails off (Профил → Известия, the "email" setting beside the push
switches); a reminder about unpaid fees comes anyway, like in the bell. Only a confirmed address
gets mail. The words are the push message's (push/texts.py), so every channel says the same thing.

Sending happens on a background thread with its own database session, like push: a slow mail
server never holds up the request that caused the notification. In tests it runs at once and the
messages are collected in the mail service's `outbox`.
"""

import logging
import uuid
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import select

from app.auth.models import User
from app.buildings.models import Building
from app.config import get_settings
from app.db import get_session_factory
from app.mail.service import mail_service
from app.mail.templates import notification_mail
from app.notifications.models import Notification
from app.push import texts
from app.push.models import PushPreference

logger = logging.getLogger("homevolve.email")

EMAIL_KINDS = frozenset(
    {
        "MEETING",
        "MEETING_CANCELLED",
        "PROTOCOL",
        "ANNOUNCEMENT",
        "FEE_REMINDER",
        "HOUSE_BOOK_DUE",
        "JOIN_REQUEST",
        "JOIN_DECIDED",
        "EXPENSE_DISPUTED",
        "WITHDRAWAL_REQUESTED",
        "BUILDING_DELETED",
    }
)
# Sent even when the person switched the e-mails off: a debt to the building is not a newsletter.
ALWAYS = frozenset({"FEE_REMINDER"})

# Addresses that can never receive mail (RFC 2606/6761), like the demo accounts. Sending to them
# from the public server would only bounce and hurt the sending domain's reputation.
_RESERVED = ("@example.com", "@example.org", "@example.net", ".example", ".test", ".invalid", ".localhost")

_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="email")


def schedule(notification_ids: set[uuid.UUID]) -> None:
    """Called after commit with the ids of the new notifications."""
    if not notification_ids:
        return
    ids = set(notification_ids)
    if get_settings().app_env == "test":
        deliver(ids)
    else:
        _executor.submit(_deliver_logged, ids)


def _deliver_logged(ids: set[uuid.UUID]) -> None:
    try:
        deliver(ids)
    except Exception:
        logger.exception("E-mail delivery failed")


def deliver(ids: set[uuid.UUID]) -> None:
    with get_session_factory()() as db:
        rows = db.execute(
            select(Notification, Building.name, User)
            .join(Building, Building.id == Notification.building_id)
            .join(User, User.id == Notification.user_id)
            .where(Notification.id.in_(ids), Notification.kind.in_(EMAIL_KINDS))
        ).all()
        if not rows:
            return
        user_ids = {user.id for _, _, user in rows}
        prefs = {
            p.user_id: p.settings
            for p in db.scalars(select(PushPreference).where(PushPreference.user_id.in_(user_ids)))
        }
        settings = get_settings()
        web = settings.app_web_url.rstrip("/")
        for notification, building_name, user in rows:
            if user.email_verified_at is None:
                continue
            if settings.app_env != "test" and user.email.lower().endswith(_RESERVED):
                continue
            always = notification.kind in ALWAYS
            if not always and prefs.get(user.id, {}).get("email") is False:
                continue
            title, detail = texts.message(notification.kind, notification.params, "", user.language)
            path = texts.target(notification.kind, notification.params, str(notification.building_id))
            mail = notification_mail(
                user.email,
                title=title,
                detail=detail,
                building=building_name,
                link=f"{web}{path}",
                always=always,
                lang=user.language,
            )
            # One failed address must not stop the others (the mail service only logs outages).
            mail_service.send(mail)
