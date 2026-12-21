"""Request and response shapes of /api/push."""

from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator
from pydantic_core import PydanticCustomError

from app.auth.schemas import CamelModel

# The browsers' own push services. The server posts to the address a browser gives, so only these
# hosts are accepted: an arbitrary address would let anyone make the server call it.
WEB_PUSH_HOSTS = (
    "fcm.googleapis.com",  # Chrome, Edge (new), Opera, Samsung Internet
    "android.googleapis.com",
    "updates.push.services.mozilla.com",  # Firefox
    ".push.apple.com",  # Safari
    ".notify.windows.com",  # Edge (old)
)


def _known_push_host(address: str) -> bool:
    parts = urlsplit(address)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or not host:
        return False
    return any(host == h or (h.startswith(".") and host.endswith(h)) for h in WEB_PUSH_HOSTS)


class PushConfig(CamelModel):
    # The VAPID public key the browser needs to subscribe; None when web push is not set up.
    web_public_key: str | None
    # Whether the server can send to Android phones (Firebase is set up).
    android: bool


class PushPreferences(CamelModel):
    """Which kinds of notifications arrive as push, for the whole account. All on by default."""

    chat: bool = True
    polls: bool = True
    meetings: bool = True
    issues: bool = True
    finance: bool = True
    announcements: bool = True
    requests: bool = True
    buildings: bool = True
    # Not a push category: the important notifications also by e-mail (notifications/email.py).
    email: bool = True

    @field_validator("*", mode="before")
    @classmethod
    def boolean_only(cls, value: object) -> object:
        if not isinstance(value, bool):
            raise PydanticCustomError("invalid", "Избери включено или изключено")
        return value


class WebKeys(CamelModel):
    p256dh: str = Field(min_length=1, max_length=200)
    auth: str = Field(min_length=1, max_length=100)


class SubscriptionIn(CamelModel):
    platform: Literal["web", "android"]
    # A browser's push endpoint (https://...) or an Android registration token.
    address: str = Field(min_length=10, max_length=2000)
    keys: WebKeys | None = None

    @model_validator(mode="after")
    def web_needs_keys(self) -> "SubscriptionIn":
        if self.platform == "web":
            if self.keys is None:
                raise PydanticCustomError("invalid", "Липсват ключовете на браузъра")
            if not _known_push_host(self.address):
                raise PydanticCustomError("invalid", "Невалиден адрес за известия")
        return self


class SubscriptionRemove(CamelModel):
    address: str = Field(min_length=10, max_length=2000)
