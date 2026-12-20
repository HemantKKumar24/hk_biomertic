import argparse
import getpass
import sys
from pathlib import Path

import uvicorn

_BACKEND_DIR = str(Path(__file__).resolve().parent)
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from bootstrap import bootstrap_platform
from config import ConfigurationError, get_settings
from database import check_db_connection, get_engine, get_session_factory
from sqlalchemy import text
from models import Base
from security import validate_password_strength


def main():
    parser = argparse.ArgumentParser(description="Manage and run the PostgreSQL-backed Gym Management FastAPI backend.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--bootstrap", action="store_true", help="Seed default gym and initial Super Admin in PostgreSQL")
    parser.add_argument("--set-super-admin-password", action="store_true", help="Interactively set the Super Admin password")
    parser.add_argument(
        "--reset-dev-db",
        action="store_true",
        help="DEVELOPMENT ONLY: Drop and recreate schema on localhost PostgreSQL (blocked in production).",
    )
    parser.add_argument(
        "--confirm-dev-reset",
        action="store_true",
        help="Required explicit confirmation flag alongside --reset-dev-db.",
    )
    options = parser.parse_args()

    ok, detail = check_db_connection()
    if not ok:
        print(f"ERROR: PostgreSQL connection failed: {detail}", file=sys.stderr)
        print("Ensure PostgreSQL is running and DATABASE_URL is configured (SQLite fallback is disabled).", file=sys.stderr)
        sys.exit(1)

    if options.reset_dev_db:
        settings = get_settings()
        if settings.app_env != "development":
            print("ERROR: --reset-dev-db is strictly disabled when APP_ENV != 'development'.", file=sys.stderr)
            sys.exit(1)
        if not any(h in settings.database_url for h in ("@localhost:", "@127.0.0.1:", "@[::1]:")):
            print("ERROR: --reset-dev-db only runs against a local PostgreSQL host (localhost / 127.0.0.1).", file=sys.stderr)
            sys.exit(1)
        if not options.confirm_dev_reset:
            print("ERROR: Pass --confirm-dev-reset alongside --reset-dev-db to wipe local development tables.", file=sys.stderr)
            sys.exit(1)
        engine = get_engine()
        Base.metadata.drop_all(bind=engine)
        with engine.begin() as conn:
            conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
        print("Local development tables dropped. Next run: alembic upgrade head")
        return

    if options.bootstrap or options.set_super_admin_password:
        pw = None
        if options.set_super_admin_password:
            pw = getpass.getpass("Enter Super Admin password (12-128 chars, upper+lower+digit): ")
            err = validate_password_strength(pw)
            if err:
                print(f"ERROR: {err}", file=sys.stderr)
                sys.exit(1)
        try:
            factory = get_session_factory()
            with factory() as db:
                res = bootstrap_platform(db, super_admin_password=pw)
            print("Bootstrap complete:", res)
        except ConfigurationError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            sys.exit(1)
        return

    uvicorn.run("main:app", app_dir=_BACKEND_DIR, host=options.host, port=options.port)


if __name__ == "__main__":
    main()
