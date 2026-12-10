import argparse
import getpass
import os
import sys
from pathlib import Path

import uvicorn

_BACKEND_DIR = str(Path(__file__).resolve().parent)
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from db import DEFAULT_DB, OWNER_MIN_LENGTH, init_db, open_db


def main():
    parser = argparse.ArgumentParser(description="Run the gym FastAPI backend on your computer.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--tls-cert", type=Path, help="Trusted HTTPS certificate in PEM format")
    parser.add_argument("--tls-key", type=Path, help="Private key for the HTTPS certificate")
    parser.add_argument("--reset-owner-password", action="store_true", help="Reset the stored owner password and exit")
    options = parser.parse_args()

    if bool(options.tls_cert) != bool(options.tls_key):
        parser.error("Provide both --tls-cert and --tls-key to enable HTTPS.")

    with open_db(options.db) as db:
        init_db(options.db)
        owner = db.execute("SELECT 1 FROM staff_accounts WHERE username = 'owner'").fetchone()

    if not owner or options.reset_owner_password:
        password = os.environ.get("GYM_OWNER_PASSWORD") or getpass.getpass(
            f"Set the super admin password for owner ({OWNER_MIN_LENGTH} to 128 characters): "
        )
        try:
            init_db(options.db, owner_password=password, reset_owner=options.reset_owner_password)
        except ValueError as err:
            parser.error(str(err))

    if options.reset_owner_password:
        print("Super admin password updated.")
        return

    os.environ["GYM_DB_PATH"] = str(options.db.resolve())
    if options.tls_cert:
        os.environ["GYM_SECURE_COOKIES"] = "1"

    uvicorn.run(
        "main:app",
        app_dir=_BACKEND_DIR,
        host=options.host,
        port=options.port,
        ssl_certfile=str(options.tls_cert) if options.tls_cert else None,
        ssl_keyfile=str(options.tls_key) if options.tls_key else None,
    )


if __name__ == "__main__":
    main()
