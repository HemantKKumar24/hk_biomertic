import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[1]
load_dotenv(ROOT_DIR / ".env", override=False)
load_dotenv(Path(__file__).resolve().parent / ".env", override=False)


class ConfigurationError(RuntimeError):
    """Raised when required production configuration is missing or invalid."""


def _is_placeholder(value: str) -> bool:
    v = value.strip()
    return v.startswith("<") and v.endswith(">")


def _clean_env(name: str, default: str = "") -> str:
    raw = os.environ.get(name, default).strip()
    return "" if _is_placeholder(raw) else raw


def _parse_pem(raw: str) -> str:
    cleaned = raw.strip()
    if (cleaned.startswith('"') and cleaned.endswith('"')) or (
        cleaned.startswith("'") and cleaned.endswith("'")
    ):
        cleaned = cleaned[1:-1]
    if _is_placeholder(cleaned):
        return ""
    return cleaned.replace("\\n", "\n").strip()


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None or not value.strip() or _is_placeholder(value):
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw or _is_placeholder(raw):
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigurationError(f"Environment variable {name} must be an integer.") from exc


def normalize_postgres_url(raw_url: str) -> str:
    url = raw_url.strip()
    if not url or "<YOUR_POSTGRES_PASSWORD>" in url or _is_placeholder(url):
        raise ConfigurationError(
            "DATABASE_URL is not configured with a valid PostgreSQL connection string. SQLite fallback is disabled."
        )
    if url.startswith("sqlite"):
        raise ConfigurationError(
            "SQLite is not permitted as the primary database. Configure PostgreSQL via DATABASE_URL."
        )
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://") :]
    elif not url.startswith("postgresql+psycopg://"):
        raise ConfigurationError(
            "DATABASE_URL must be a PostgreSQL connection string (postgresql:// or postgresql+psycopg://)."
        )
    return url


@dataclass(frozen=True)
class Settings:
    app_env: str
    app_base_url: str
    database_url: str
    initial_super_admin_email: str

    jwt_algorithm: str
    jwt_issuer: str
    jwt_audience: str
    jwt_private_key: str
    jwt_public_key: str
    mfa_encryption_key: str
    qr_signing_secret: str

    access_minutes_user: int
    access_minutes_admin: int
    access_minutes_super_admin: int

    refresh_days_user: int
    refresh_days_admin: int
    refresh_hours_super_admin: int

    idle_minutes_user: int
    idle_minutes_admin: int
    idle_minutes_super_admin: int

    absolute_hours_user: int
    absolute_hours_admin: int
    absolute_hours_super_admin: int
    super_admin_reauth_minutes: int

    cors_allowed_origins: tuple[str, ...]
    cookie_secure: bool
    cookie_samesite: str
    cookie_domain: str | None

    email_provider: str
    smtp_host: str
    smtp_port: int
    smtp_username: str
    smtp_password: str
    email_from: str
    email_from_name: str
    email_reply_to: str
    resend_api_key: str
    brevo_api_key: str
    sendgrid_api_key: str
    postmark_server_token: str

    gym_name: str
    gym_whatsapp: str

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    def access_minutes_for_role(self, role: str) -> int:
        if role == "SUPER_ADMIN":
            return self.access_minutes_super_admin
        if role == "ADMIN":
            return self.access_minutes_admin
        return self.access_minutes_user

    def refresh_seconds_for_role(self, role: str) -> int:
        if role == "SUPER_ADMIN":
            return self.refresh_hours_super_admin * 3600
        if role == "ADMIN":
            return self.refresh_days_admin * 86400
        return self.refresh_days_user * 86400

    def idle_seconds_for_role(self, role: str) -> int:
        if role == "SUPER_ADMIN":
            return self.idle_minutes_super_admin * 60
        if role == "ADMIN":
            return self.idle_minutes_admin * 60
        return self.idle_minutes_user * 60

    def absolute_seconds_for_role(self, role: str) -> int:
        if role == "SUPER_ADMIN":
            return self.absolute_hours_super_admin * 3600
        if role == "ADMIN":
            return self.absolute_hours_admin * 3600
        return self.absolute_hours_user * 3600


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    app_env = (_clean_env("APP_ENV") or _clean_env("VERCEL_ENV") or "development").lower()
    vercel_prod_host = _clean_env("VERCEL_PROJECT_PRODUCTION_URL", "")
    vercel_host = _clean_env("VERCEL_URL", "")
    vercel_origins = [f"https://{h}" for h in (vercel_prod_host, vercel_host) if h]
    default_base_url = (
        f"https://{vercel_prod_host or vercel_host}"
        if (vercel_prod_host or vercel_host)
        else "http://localhost:3000"
    )
    raw_origins = _clean_env("CORS_ALLOWED_ORIGINS", "")
    if not raw_origins:
        raw_origins = ",".join(vercel_origins) if vercel_origins else "http://localhost:3000,http://127.0.0.1:3000"
    origins = tuple(
        o.strip().rstrip("/")
        for o in raw_origins.split(",")
        if o.strip() and o.strip() != "*" and not _is_placeholder(o)
    )
    if not origins:
        origins = tuple(dict.fromkeys(vercel_origins)) if vercel_origins else ("http://localhost:3000",)

    algo = _clean_env("JWT_ALGORITHM", "RS256").upper() or "RS256"
    if algo not in {"RS256", "ES256"}:
        raise ConfigurationError("JWT_ALGORITHM must be RS256 or ES256.")

    samesite = _clean_env("COOKIE_SAMESITE", "lax").lower() or "lax"
    if samesite not in {"lax", "strict", "none"}:
        samesite = "lax"

    cookie_secure_default = app_env == "production"
    cookie_domain = _clean_env("COOKIE_DOMAIN", "") or None

    raw_db = os.environ.get("DATABASE_URL", "")
    db_url = ""
    if raw_db.strip() and "<YOUR_POSTGRES_PASSWORD>" not in raw_db and not _is_placeholder(raw_db):
        db_url = normalize_postgres_url(raw_db)

    return Settings(
        app_env=app_env,
        app_base_url=(_clean_env("APP_BASE_URL", default_base_url) or default_base_url).rstrip("/"),
        database_url=db_url,
        initial_super_admin_email=_clean_env("INITIAL_SUPER_ADMIN_EMAIL", "").lower(),
        jwt_algorithm=algo,
        jwt_issuer=_clean_env("JWT_ISSUER", "gym-management-api") or "gym-management-api",
        jwt_audience=_clean_env("JWT_AUDIENCE", "gym-management-portal") or "gym-management-portal",
        jwt_private_key=_parse_pem(os.environ.get("JWT_PRIVATE_KEY", "")),
        jwt_public_key=_parse_pem(os.environ.get("JWT_PUBLIC_KEY", "")),
        mfa_encryption_key=_clean_env("MFA_ENCRYPTION_KEY", ""),
        qr_signing_secret=_clean_env("GYM_QR_SECRET", ""),
        access_minutes_user=_parse_int("ACCESS_TOKEN_EXPIRE_MINUTES_USER", 15),
        access_minutes_admin=_parse_int("ACCESS_TOKEN_EXPIRE_MINUTES_ADMIN", 10),
        access_minutes_super_admin=_parse_int("ACCESS_TOKEN_EXPIRE_MINUTES_SUPER_ADMIN", 5),
        refresh_days_user=_parse_int("REFRESH_TOKEN_EXPIRE_DAYS_USER", 7),
        refresh_days_admin=_parse_int("REFRESH_TOKEN_EXPIRE_DAYS_ADMIN", 7),
        refresh_hours_super_admin=_parse_int("REFRESH_TOKEN_EXPIRE_HOURS_SUPER_ADMIN", 8),
        idle_minutes_user=_parse_int("SESSION_IDLE_TIMEOUT_USER_MINUTES", 30),
        idle_minutes_admin=_parse_int("SESSION_IDLE_TIMEOUT_ADMIN_MINUTES", 30),
        idle_minutes_super_admin=_parse_int("SESSION_IDLE_TIMEOUT_SUPER_ADMIN_MINUTES", 15),
        absolute_hours_user=_parse_int("SESSION_ABSOLUTE_TIMEOUT_USER_HOURS", 12),
        absolute_hours_admin=_parse_int("SESSION_ABSOLUTE_TIMEOUT_ADMIN_HOURS", 12),
        absolute_hours_super_admin=_parse_int("SESSION_ABSOLUTE_TIMEOUT_SUPER_ADMIN_HOURS", 8),
        super_admin_reauth_minutes=_parse_int("SUPER_ADMIN_REAUTH_MINUTES", 60),
        cors_allowed_origins=origins,
        cookie_secure=_parse_bool(os.environ.get("COOKIE_SECURE"), default=cookie_secure_default),
        cookie_samesite=samesite,
        cookie_domain=cookie_domain,
        email_provider=_clean_env("EMAIL_PROVIDER", "disabled").lower() or "disabled",
        smtp_host=_clean_env("SMTP_HOST", ""),
        smtp_port=_parse_int("SMTP_PORT", 587),
        smtp_username=_clean_env("SMTP_USERNAME", ""),
        smtp_password="" if _is_placeholder(os.environ.get("SMTP_PASSWORD", "")) else os.environ.get("SMTP_PASSWORD", ""),
        email_from=_clean_env("EMAIL_FROM", ""),
        email_from_name=_clean_env("EMAIL_FROM_NAME", "Gym Management") or "Gym Management",
        email_reply_to=_clean_env("EMAIL_REPLY_TO", ""),
        resend_api_key=_clean_env("RESEND_API_KEY", ""),
        brevo_api_key=_clean_env("BREVO_API_KEY", ""),
        sendgrid_api_key=_clean_env("SENDGRID_API_KEY", ""),
        postmark_server_token=_clean_env("POSTMARK_SERVER_TOKEN", ""),
        gym_name=_clean_env("GYM_NAME", "TEAM MUSCLE FITNESS") or "TEAM MUSCLE FITNESS",
        gym_whatsapp=_clean_env("GYM_WHATSAPP", ""),
    )
