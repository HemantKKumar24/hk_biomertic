import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

_BACKEND_DIR = str(Path(__file__).resolve().parent)
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from config import ConfigurationError, get_settings
from database import DatabaseUnavailableError, check_db_connection
from routers import admin_router, auth_router, entry_router, public_router, super_admin_router, user_router

logger = logging.getLogger("gym.app")
MAX_BODY_BYTES = 1_048_576  # 1 MB


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ok, detail = check_db_connection()
    if not ok:
        logger.error("PostgreSQL startup check failed: %s", detail)
    else:
        logger.info("PostgreSQL connection verified.")
    yield


settings = get_settings()
app = FastAPI(
    title=settings.gym_name,
    version="4.0.0",
    lifespan=lifespan,
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_allowed_origins),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Accept", "X-CSRF-Token", "X-Scanner-Token"],
)


@app.middleware("http")
async def security_and_payload_middleware(request: Request, call_next):
    content_length = request.headers.get("content-length")
    if content_length and content_length.isdigit() and int(content_length) > MAX_BODY_BYTES:
        return JSONResponse(status_code=413, content={"detail": "Request payload too large."})

    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Permissions-Policy"] = "camera=(self), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none';"
    if settings.is_production or settings.cookie_secure:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


@app.exception_handler(DatabaseUnavailableError)
async def db_unavailable_handler(_request: Request, exc: DatabaseUnavailableError):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.exception_handler(ConfigurationError)
async def config_error_handler(_request: Request, exc: ConfigurationError):
    return JSONResponse(status_code=500, content={"detail": str(exc)})


app.include_router(auth_router.router, prefix="/api/auth")
app.include_router(auth_router.router, prefix="/auth")
app.include_router(public_router.router)
app.include_router(entry_router.router)
app.include_router(user_router.router)
app.include_router(admin_router.router)
app.include_router(super_admin_router.router)
