from collections.abc import Generator

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from config import ConfigurationError, get_settings, normalize_postgres_url


class Base(DeclarativeBase):
    pass


class DatabaseUnavailableError(RuntimeError):
    """Raised when PostgreSQL cannot be reached or is unconfigured."""


_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    global _engine, _session_factory
    if _engine is None:
        settings = get_settings()
        if not settings.database_url:
            raise ConfigurationError(
                "DATABASE_URL is not configured. PostgreSQL is required; SQLite fallback is disabled."
            )
        url = normalize_postgres_url(settings.database_url)
        _engine = create_engine(
            url,
            pool_pre_ping=True,
            pool_size=10,
            max_overflow=20,
            connect_args={"connect_timeout": 5},
            future=True,
        )
        _session_factory = sessionmaker(bind=_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    return _engine


def reset_engine_cache() -> None:
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None


def get_session_factory() -> sessionmaker[Session]:
    if _session_factory is None:
        get_engine()
    assert _session_factory is not None
    return _session_factory


def get_db() -> Generator[Session, None, None]:
    try:
        factory = get_session_factory()
        db = factory()
    except ConfigurationError as exc:
        raise DatabaseUnavailableError(str(exc)) from exc
    except SQLAlchemyError as exc:
        raise DatabaseUnavailableError(f"PostgreSQL connection failed: {exc.__class__.__name__}") from exc

    try:
        yield db
    finally:
        db.close()


def check_db_connection() -> tuple[bool, str]:
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, "PostgreSQL connected"
    except ConfigurationError as exc:
        return False, str(exc)
    except SQLAlchemyError as exc:
        return False, f"PostgreSQL unreachable: {exc.__class__.__name__}"
