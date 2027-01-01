"""Entry point of the HomEvolve API.

A modular monolith: each business area is its own package with models, schemas, service
and router (see docs/how-it-works.md). New modules are added in `create_app`.

Run locally:  uv run uvicorn app.main:app --reload --port 3000
"""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from sqlalchemy import text
from sqlalchemy.orm import Session as DbSession

from app.access import device_link
from app.access.device_connections import DeviceConnections
from app.access.device_endpoint import router as device_router
from app.access.router import router as access_router
from app.auth.router import router as auth_router
from app.buildings.router import router as buildings_router
from app.cash.router import router as cash_router
from app.chat.router import router as chat_router
from app.community.router import router as community_router
from app.config import get_settings
from app.db import get_db, get_session_factory
from app.errors import ApiError, error_response, install_error_handlers
from app.feed.router import router as feed_router
from app.finance.charges import generate_current_month
from app.finance.router import router as finance_router
from app.images.router import router as images_router
from app.library.router import router as library_router
from app.meetings.router import router as meetings_router
from app.notifications.reminders import run_reminders
from app.notifications.router import router as notifications_router
from app.profile.router import router as profile_router
from app.providers.router import router as providers_router
from app.push.router import router as push_router
from app.rate_limit import DEFAULT_LIMIT, check
from app.web import WEB_CSP, install_web_app

logging.basicConfig(level=logging.INFO)

# Security headers on every response (what helmet did in the first version).
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    # The API serves JSON only: nothing may load scripts or frames from it.
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Cross-Origin-Opener-Policy": "same-origin",
}

health_router = APIRouter()


@health_router.get("/health")
def health(db: Annotated[DbSession, Depends(get_db)]) -> dict[str, str]:
    """Used by the hosting platform to know the server and its database are reachable."""
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """On start-up: charge the current month (FIN03). Safe to repeat; a failure must not stop the API."""
    if get_settings().app_env != "test":
        try:
            with get_session_factory()() as db:
                generate_current_month(db)
        except Exception:
            logging.getLogger("homevolve").exception("Monthly charges failed at start-up")
    reminders = asyncio.create_task(run_reminders()) if get_settings().app_env != "test" else None
    try:
        yield
    finally:
        if reminders:
            reminders.cancel()
            with suppress(asyncio.CancelledError):
                await reminders
        await _app.state.device_connections.close()


def create_app() -> FastAPI:
    settings = get_settings()
    # The interactive API documentation is handy locally but not published in production.
    docs = settings.app_env != "production"
    app = FastAPI(
        title="HomEvolve API",
        docs_url="/api/docs" if docs else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if docs else None,
        lifespan=lifespan,
    )
    app.state.device_connections = DeviceConnections()
    device_link.links = app.state.device_connections
    install_error_handlers(app)

    @app.middleware("http")
    async def rate_limit_and_headers(request: Request, call_next):
        # Heroku ends HTTPS in its router and tells us the original scheme in X-Forwarded-Proto.
        # A plain http:// visit would send the password unencrypted, so it is sent to https://
        # first (308 keeps the method and body). HSTS then keeps the browser on https for a year.
        if settings.app_env == "production" and request.headers.get("x-forwarded-proto") == "http":
            target = request.url.replace(scheme="https")
            return RedirectResponse(str(target), status_code=308, headers=SECURITY_HEADERS)
        # The health check is called by uptime monitors and must never be throttled.
        if request.url.path != "/api/health" and request.method != "OPTIONS":
            try:
                check(request, "default", DEFAULT_LIMIT)
            except ApiError as error:
                response = error_response(error.status, error.code, error.message)
                response.headers.update(SECURITY_HEADERS)
                return response
        response = await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        if not request.url.path.startswith("/api"):
            # The web app's pages (see web.py) need their own scripts and styles.
            response.headers["Content-Security-Policy"] = WEB_CSP
        return response

    # Added last so it runs first: preflight requests are answered before anything else.
    # Only the known app origins may call the API from a browser or the Android WebView.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "Authorization", "Idempotency-Key"],
    )

    app.include_router(health_router, prefix="/api")
    app.include_router(auth_router, prefix="/api")
    app.include_router(profile_router, prefix="/api")
    app.include_router(buildings_router, prefix="/api")
    app.include_router(feed_router, prefix="/api")
    app.include_router(finance_router, prefix="/api")
    app.include_router(cash_router, prefix="/api")
    app.include_router(chat_router, prefix="/api")
    app.include_router(community_router, prefix="/api")
    app.include_router(meetings_router, prefix="/api")
    app.include_router(access_router, prefix="/api")
    app.include_router(device_router, prefix="/api")
    app.include_router(library_router, prefix="/api")
    app.include_router(providers_router, prefix="/api")
    app.include_router(notifications_router, prefix="/api")
    app.include_router(push_router, prefix="/api")
    app.include_router(images_router, prefix="/api")
    # Last: everything that is not an API address is the web app (only when it is built).
    install_web_app(app, settings.web_dist_dir)
    return app


app = create_app()
