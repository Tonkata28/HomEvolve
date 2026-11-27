"""Serves the built web app (apps/mobile/dist) from the same server as the API.

On Heroku one server answers both: addresses under /api go to the API, everything else is the
web app. Locally WEB_DIST_DIR is empty and nothing changes (the app runs on Vite's own server).

The web app has its own routes (/join, /profile, ...) that exist only in the browser, so an
address that is not a real file gets index.html and React shows the right screen.
"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from app.errors import ErrorCode, error_response

# Looser than the API's policy: the page needs its own scripts, styles, images, workers (OCR)
# and a WebSocket to the same server. Still nothing from other sites, and no frames.
WEB_CSP = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self' 'wasm-unsafe-eval'",
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data: blob:",
        "font-src 'self' data:",
        "connect-src 'self' wss: data: blob:",
        "worker-src 'self' blob:",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)


def install_web_app(app: FastAPI, dist: str) -> None:
    """Adds the catch-all route last, after every API router."""
    if not dist:
        return
    root = Path(dist).resolve()
    index = root / "index.html"
    if not index.is_file():
        raise RuntimeError(f"WEB_DIST_DIR={dist} has no index.html; build the web app first")

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def web_app(path: str):
        if path == "api" or path.startswith("api/"):
            # An unknown API address stays a JSON 404, never the web page.
            return error_response(404, ErrorCode.NOT_FOUND, "Not found")
        file = (root / path).resolve()
        # resolve() + is_relative_to: "../" in the address cannot reach files outside dist.
        if path and file.is_file() and file.is_relative_to(root):
            # Files in assets/ have a content hash in their name, so they never change.
            cache = "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
            return FileResponse(file, headers={"Cache-Control": cache})
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
