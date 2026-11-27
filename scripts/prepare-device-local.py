"""Prepare the actual project for local WSS. Never contacts a cloud database or prints keys."""

import ipaddress
import json
import os
import re
import secrets
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "apps/api/.local-device"
DB_URL = "postgresql://homevolve:homevolve@127.0.0.1:5432/homevolve"


def run(*args):
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def main():
    host = os.environ["HOMEVOLVE_LOCAL_IP"]
    ipaddress.IPv4Address(host)
    RUNTIME.mkdir(mode=0o700, exist_ok=True)
    config_file = RUNTIME / "config.json"
    config = (
        json.loads(config_file.read_text())
        if config_file.exists()
        else {
            "jwt_secret": secrets.token_hex(32),
            "device_master_key": secrets.token_hex(32),
        }
    )
    os.environ.update(
        APP_ENV="development",
        DATABASE_URL=DB_URL,
        JWT_SECRET=config["jwt_secret"],
        DEVICE_MASTER_KEY=config["device_master_key"],
        APP_WEB_URL="http://localhost:5173",
        CORS_ORIGINS="http://localhost:5173",
        STRIPE_SECRET_KEY="",
        STRIPE_WEBHOOK_SECRET="",
    )
    ca, cert, key = RUNTIME / "ca.crt", RUNTIME / "server.crt", RUNTIME / "server.key"
    valid = (
        cert.exists()
        and subprocess.run(
            ["openssl", "x509", "-in", str(cert), "-checkend", "86400", "-noout"],
            capture_output=True,
            check=False,
        ).returncode
        == 0
    )
    if (
        config.get("certificate_ip") != host
        or not ca.exists()
        or not key.exists()
        or not valid
    ):
        ca_config = RUNTIME / "ca.cnf"
        ca_config.write_text(
            "[req]\nprompt=no\ndistinguished_name=dn\nx509_extensions=ca\n"
            "[dn]\nCN=HomEvolve local development CA\n[ca]\nbasicConstraints=critical,CA:TRUE,pathlen:0\n"
            "keyUsage=critical,keyCertSign,cRLSign\nsubjectKeyIdentifier=hash\n"
        )
        server_config = RUNTIME / "server.cnf"
        server_config.write_text(
            "[req]\nprompt=no\ndistinguished_name=dn\n[dn]\nCN=HomEvolve local API\n"
            "[server]\nbasicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\n"
            "extendedKeyUsage=serverAuth\nsubjectAltName=@names\n[names]\nDNS.1=localhost\n"
            f"IP.1=127.0.0.1\nIP.2={host}\n"
        )
        run(
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-sha256",
            "-days",
            "30",
            "-config",
            str(ca_config),
            "-keyout",
            str(RUNTIME / "ca.key"),
            "-out",
            str(ca),
        )
        run(
            "openssl",
            "req",
            "-new",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-sha256",
            "-config",
            str(server_config),
            "-keyout",
            str(key),
            "-out",
            str(RUNTIME / "server.csr"),
        )
        run(
            "openssl",
            "x509",
            "-req",
            "-sha256",
            "-days",
            "30",
            "-in",
            str(RUNTIME / "server.csr"),
            "-CA",
            str(ca),
            "-CAkey",
            str(RUNTIME / "ca.key"),
            "-CAcreateserial",
            "-out",
            str(cert),
            "-extfile",
            str(server_config),
            "-extensions",
            "server",
        )
        config["certificate_ip"] = host
    for private in [RUNTIME / "ca.key", key]:
        private.chmod(0o600)

    # Imports occur only after the connection has been forced to the local development DB.
    import sys

    sys.path.insert(0, str(ROOT / "apps/api"))
    import uuid

    from alembic import command
    from alembic.config import Config
    from app.access.device_security import derive_key
    from app.access.models import AccessDevice
    from app.db import get_session_factory

    cfg = Config(str(ROOT / "apps/api/alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "apps/api/alembic"))
    cfg.attributes["database_url"] = DB_URL.replace(
        "postgresql://", "postgresql+psycopg://"
    )
    command.upgrade(cfg, "head")
    with get_session_factory()() as db:
        # Provisioning is explicit. Never select a demo entrance or recreate a revoked device.
        configured_id = config.get("device_id")
        device = (
            db.get(AccessDevice, uuid.UUID(configured_id)) if configured_id else None
        )
        if device is None or device.revoked_at is not None:
            config.update(host=host, database_url=DB_URL)
            config_file.write_text(json.dumps(config, indent=2))
            config_file.chmod(0o600)
            print(
                "Local API ready; no active ESP32 pairing. Configure a device explicitly to enable it."
            )
            return
        device_id, device_key = (
            str(device.id),
            derive_key(device.id, device.key_version),
        )

    private_header = ROOT / "firmware/esp32/include/secrets.h"
    if not private_header.exists():
        raise RuntimeError(
            "Fill the existing Wi-Fi settings in firmware/esp32/include/secrets.h first"
        )
    header = private_header.read_text()
    for name, value in {
        "WS_HOST": host,
        "DEVICE_ID": device_id,
        "DEVICE_KEY": device_key,
    }.items():
        header, count = re.subn(
            r"(const char\* " + name + r'\s*=\s*)"(?:\\.|[^"\\])*"',
            lambda m, value=value: m.group(1) + json.dumps(value),
            header,
        )
        if count != 1:
            raise RuntimeError("Cannot locate " + name + " in private settings")
    header, count = re.subn(
        r"(const unsigned short WS_PORT\s*=\s*)[0-9]+", r"\g<1>3443", header
    )
    if count != 1:
        raise RuntimeError("Cannot locate WS_PORT in private settings")
    header, count = re.subn(
        r'const char\* ROOT_CA\s*=\s*R"PEM\(.*?\)PEM";',
        lambda _: 'const char* ROOT_CA = R"PEM(\n' + ca.read_text() + ')PEM";',
        header,
        flags=re.DOTALL,
    )
    if count != 1:
        raise RuntimeError("Cannot locate ROOT_CA in private settings")
    temporary = private_header.with_suffix(".h.tmp")
    temporary.write_text(header)
    temporary.chmod(0o600)
    temporary.replace(private_header)
    config.update(
        host=host, device_id=device_id, device_key=device_key, database_url=DB_URL
    )
    config_file.write_text(json.dumps(config, indent=2))
    config_file.chmod(0o600)
    print(
        "Local WSS configured. Existing Wi-Fi declarations preserved; keys not printed."
    )


if __name__ == "__main__":
    main()
