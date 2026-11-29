"""Rate limiting: independent budgets for signed-in users sharing an IP address.

A fixed one-minute window per budget and identity. Kept in memory, which is enough for the
single server process the project runs.

- General requests: 120 per minute per signed user, or per IP when unsigned.
- Passwords, codes and e-mail sending: 10 per minute (`sensitive_limit` on the route).
"""

import threading
import time
import uuid

import jwt
from fastapi import Request

from app.config import get_settings
from app.errors import ApiError, ErrorCode

WINDOW_SECONDS = 60
DEFAULT_LIMIT = 120
SENSITIVE_LIMIT = 10


class RateLimiter:
    def __init__(self) -> None:
        # key -> (start of the current window, requests counted in it)
        self._windows: dict[str, tuple[float, int]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int) -> bool:
        """Counts one request. Returns False when the limit for this window is already used up."""
        now = time.monotonic()
        with self._lock:
            started, count = self._windows.get(key, (now, 0))
            if now - started >= WINDOW_SECONDS:
                started, count = now, 0
            count += 1
            self._windows[key] = (started, count)
            if len(self._windows) > 10_000:
                self._forget_old(now)
            return count <= limit

    def reset(self) -> None:
        with self._lock:
            self._windows.clear()

    def _forget_old(self, now: float) -> None:
        self._windows = {k: v for k, v in self._windows.items() if now - v[0] < WINDOW_SECONDS}


limiter = RateLimiter()


def limiter_enabled() -> bool:
    settings = get_settings()
    # The switch exists for browser tests only and never works in production.
    return settings.app_env == "production" or not settings.rate_limit_disabled


def client_address(request: Request) -> str:
    # On Heroku the router adds the real address as the LAST entry of X-Forwarded-For. Earlier
    # entries come from the client and can be made up, so only the last one counts.
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded and get_settings().app_env == "production":
        return forwarded.rsplit(",", 1)[-1].strip()
    return request.client.host if request.client else "unknown"


def general_identity(request: Request) -> str:
    """Use only a verified signed subject for the general budget; never trust raw headers.

    This does not authorize requests: route authentication still checks the session in the DB.
    Sensitive endpoints always retain their separate IP-based budget.
    """
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "bearer" and token:
        try:
            payload = jwt.decode(
                token,
                get_settings().jwt_secret,
                algorithms=["HS256"],
                options={"require": ["sub", "sid", "exp"]},
            )
            subject = uuid.UUID(payload["sub"])
            uuid.UUID(payload["sid"])
            return f"user:{subject}"
        except (jwt.PyJWTError, ValueError, TypeError, AttributeError):
            pass
    return f"ip:{client_address(request)}"


def check(request: Request, bucket: str, limit: int) -> None:
    if not limiter_enabled():
        return
    identity = general_identity(request) if bucket == "default" else client_address(request)
    if not limiter.hit(f"{bucket}:{identity}", limit):
        raise ApiError(429, ErrorCode.RATE_LIMITED, "Too many requests")


def sensitive_limit(request: Request) -> None:
    """Route dependency: `dependencies=[Depends(sensitive_limit)]`. Counted per route."""
    check(request, f"sensitive:{request.url.path}", SENSITIVE_LIMIT)
