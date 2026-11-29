#!/usr/bin/env python3
"""Save LiveKit credentials locally. Never prints secrets or changes Heroku settings."""

import getpass
import json
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import urlsplit


def main():
    root = Path(__file__).resolve().parents[1]
    target = root / "apps/api/.env"
    url = input("LiveKit Project URL (wss://...livekit.cloud): ").strip().rstrip("/")
    parsed = urlsplit(url)
    if (
        parsed.scheme != "wss"
        or not parsed.hostname
        or not parsed.hostname.endswith(".livekit.cloud")
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.path
    ):
        raise SystemExit("Use the wss:// Project URL from LiveKit Cloud settings.")
    key = getpass.getpass("LiveKit API key (hidden): ").strip()
    secret = getpass.getpass("LiveKit API secret (hidden): ").strip()
    if not key or len(secret) < 24 or any(c in key + secret for c in "\r\n"):
        raise SystemExit("Missing or invalid API credentials.")
    text = target.read_text() if target.exists() else ""
    for name, value in {
        "LIVEKIT_URL": url,
        "LIVEKIT_API_KEY": key,
        "LIVEKIT_API_SECRET": secret,
    }.items():
        line = name + "=" + json.dumps(value)
        pattern = r"^" + name + r"=.*$"
        text = (
            re.sub(pattern, lambda _: line, text, flags=re.M)
            if re.search(pattern, text, re.M)
            else text.rstrip() + "\n" + line + "\n"
        )
    handle, path = tempfile.mkstemp(dir=target.parent, prefix=".video-settings-")
    try:
        os.fchmod(handle, 0o600)
        with os.fdopen(handle, "w") as file:
            file.write(text)
        os.replace(path, target)
    finally:
        if os.path.exists(path):
            os.unlink(path)
    print(
        "Saved in apps/api/.env. Restart the local API. No keys were printed or uploaded."
    )


if __name__ == "__main__":
    main()
