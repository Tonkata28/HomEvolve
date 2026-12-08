"""Sends a push message for each new notification, after the transaction that made it commits.

Sending happens on a background thread with its own database session, so a slow push service
never holds up the request that caused the notification. A device the push service no longer knows
(the app was removed, the browser forgot the site) is deleted from the list.

In tests nothing leaves the process: messages are collected in `outbox`.
"""

import base64
import json
import logging
import threading
import uuid
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

import requests
from sqlalchemy import delete, select

from app.auth.models import User
from app.buildings.models import Building
from app.config import get_settings
from app.db import get_session_factory
from app.notifications.models import Notification
from app.push import texts
from app.push.models import PushPreference, PushSubscription

logger = logging.getLogger("homevolve.push")

# The switch in Профил → Известия → Push that each kind follows (see PushPreferences).
CATEGORY: dict[str, str] = {
    "CHAT_MESSAGE": "chat",
    "POLL": "polls",
    "POLL_DEADLINE": "polls",
    "ISSUE_CREATED": "issues",
    "FEE_CHARGED": "finance",
    "MEETING": "meetings",
    "MEETING_CANCELLED": "meetings",
    "PROTOCOL": "meetings",
    "ISSUE_STATUS": "issues",
    "WITHDRAWAL_DECIDED": "issues",
    "CASH_RECEIPT": "finance",
    "PAYMENT": "finance",
    "FEE_REMINDER": "finance",
    "ANNOUNCEMENT": "announcements",
    "JOIN_REQUEST": "requests",
    "JOIN_DECIDED": "requests",
    "BUILDING_DELETED": "buildings",
    "HOUSE_BOOK_DUE": "buildings",
    "ISSUE_NOTE": "issues",
    "ISSUE_CONFIRMED": "issues",
    "WITHDRAWAL_REQUESTED": "issues",
    "POLL_CLOSED": "polls",
    "MEETING_SOON": "meetings",
    "MEETING_STARTED": "meetings",
    "EXPENSE_ADDED": "finance",
    "EXPENSE_DISPUTED": "finance",
    "EXPENSE_DECIDED": "finance",
    "CASH_CHECK": "finance",
    "CONTROLLER_APPOINTED": "finance",
    "FEE_RULES_CHANGED": "finance",
    "DOCUMENT_ADDED": "buildings",
    "OFFER_TOPIC": "buildings",
    "OFFER_ADDED": "buildings",
    "OFFER_CHOSEN": "buildings",
    "CHAT_GROUP_ADDED": "chat",
    "CHAT_MENTION": "chat",
    "CHAT_REACTION": "chat",
}

# A message the phone could not get within a day is no longer worth showing.
TTL_SECONDS = 24 * 60 * 60
TIMEOUT_SECONDS = 10
FCM_SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
ANDROID_CHANNEL = "homevolve"


@dataclass
class OutgoingPush:
    user_id: uuid.UUID
    platform: str
    address: str
    payload: dict[str, str]


class _Gone(Exception):
    """The push service says this device is no longer subscribed."""


outbox: list[OutgoingPush] = []
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="push")
_fcm_lock = threading.Lock()
_fcm_credentials: Any = None


# ── what is set up ──


def web_public_key() -> str | None:
    settings = get_settings()
    if settings.vapid_public_key and settings.vapid_private_key.get_secret_value():
        return settings.vapid_public_key
    return None


def _service_account() -> dict | None:
    raw = get_settings().firebase_service_account.get_secret_value().strip()
    if not raw:
        return None
    try:
        text = raw if raw.startswith("{") else base64.b64decode(raw).decode()
        info = json.loads(text)
    except ValueError:
        logger.error("FIREBASE_SERVICE_ACCOUNT is not valid JSON; Android push is off")
        return None
    return info if info.get("project_id") else None


def android_enabled() -> bool:
    return _service_account() is not None


def enabled() -> bool:
    return get_settings().app_env == "test" or web_public_key() is not None or android_enabled()


# ── after a notification is saved ──


def schedule(notification_ids: set[uuid.UUID]) -> None:
    """Called after commit with the ids of the new notifications."""
    if not notification_ids or not enabled():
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
        logger.exception("Push delivery failed")


def deliver(ids: set[uuid.UUID]) -> None:
    with get_session_factory()() as db:
        rows = db.execute(
            select(Notification, Building.name, User.language)
            .join(Building, Building.id == Notification.building_id)
            .join(User, User.id == Notification.user_id)
            .where(Notification.id.in_(ids))
        ).all()
        if not rows:
            return
        user_ids = {n.user_id for n, _, _ in rows}
        prefs = {
            p.user_id: p.settings
            for p in db.scalars(select(PushPreference).where(PushPreference.user_id.in_(user_ids)))
        }
        devices: dict[uuid.UUID, list[PushSubscription]] = defaultdict(list)
        for sub in db.scalars(select(PushSubscription).where(PushSubscription.user_id.in_(user_ids))):
            devices[sub.user_id].append(sub)

        gone: set[uuid.UUID] = set()
        for notification, building_name, language in rows:
            category = CATEGORY.get(notification.kind)
            if category and prefs.get(notification.user_id, {}).get(category) is False:
                continue
            title, body = texts.message(notification.kind, notification.params, building_name, language)
            payload = {
                "id": str(notification.id),
                "title": title,
                "body": body,
                "url": texts.target(notification.kind, notification.params, str(notification.building_id)),
            }
            for device in devices.get(notification.user_id, []):
                if device.id in gone:
                    continue
                try:
                    _send(device, payload)
                except _Gone:
                    gone.add(device.id)
                except Exception:
                    logger.warning("Push to a %s device failed", device.platform, exc_info=True)
        if gone:
            db.execute(delete(PushSubscription).where(PushSubscription.id.in_(gone)))
            db.commit()


def _send(device: PushSubscription, payload: dict[str, str]) -> None:
    if get_settings().app_env == "test":
        outbox.append(OutgoingPush(device.user_id, device.platform, device.address, payload))
        return
    if device.platform == "web":
        _send_web(device, payload)
    elif device.platform == "android":
        _send_android(device.address, payload)


# ── Web Push (browsers) ──


def _send_web(device: PushSubscription, payload: dict[str, str]) -> None:
    from pywebpush import WebPushException, webpush

    settings = get_settings()
    if not web_public_key():
        return
    try:
        webpush(
            subscription_info={"endpoint": device.address, "keys": device.keys or {}},
            data=json.dumps(payload, ensure_ascii=False),
            vapid_private_key=settings.vapid_private_key.get_secret_value(),
            vapid_claims={"sub": settings.vapid_subject},
            ttl=TTL_SECONDS,
            timeout=TIMEOUT_SECONDS,
        )
    except WebPushException as error:
        status = error.response.status_code if error.response is not None else None
        if status in (404, 410):
            raise _Gone from error
        raise


# ── Firebase Cloud Messaging (the Android app) ──


def _fcm_token(info: dict) -> str:
    """An OAuth token for FCM, renewed shortly before it expires (about once an hour)."""
    global _fcm_credentials
    from google.auth.transport.requests import Request
    from google.oauth2 import service_account

    with _fcm_lock:
        if _fcm_credentials is None:
            _fcm_credentials = service_account.Credentials.from_service_account_info(info, scopes=[FCM_SCOPE])
        if not _fcm_credentials.valid:
            _fcm_credentials.refresh(Request())
        return _fcm_credentials.token


def _send_android(token: str, payload: dict[str, str]) -> None:
    info = _service_account()
    if info is None:
        return
    message = {
        "token": token,
        "notification": {"title": payload["title"], "body": payload["body"]},
        # Read by the app when the message is tapped (src/lib/push.ts).
        "data": payload,
        "android": {
            "priority": "high",
            "ttl": f"{TTL_SECONDS}s",
            "notification": {
                "channel_id": ANDROID_CHANNEL,
                "icon": "ic_stat_homevolve",
                "color": "#0A4E81",
                "tag": payload["id"],
            },
        },
    }
    response = requests.post(
        f"https://fcm.googleapis.com/v1/projects/{info['project_id']}/messages:send",
        json={"message": message},
        headers={"Authorization": f"Bearer {_fcm_token(info)}"},
        timeout=TIMEOUT_SECONDS,
    )
    if response.ok:
        return
    error = response.text
    if response.status_code == 404 or "UNREGISTERED" in error:
        raise _Gone
    if response.status_code == 400 and "registration token" in error.lower():
        raise _Gone
    response.raise_for_status()
