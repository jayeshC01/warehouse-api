import os
from datetime import timedelta
from pathlib import Path

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


IS_PRODUCTION = os.environ.get("DJANGO_ENV", "development").strip().lower() == "production"

DEBUG = False

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if IS_PRODUCTION:
        raise RuntimeError("DJANGO_SECRET_KEY must be set when DJANGO_ENV=production.")
    SECRET_KEY = "insecure-local-development-key-do-not-use-in-production"

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost")

INSTALLED_APPS = [
    "corsheaders",
    "rest_framework",
    "warehouse",
]

MIDDLEWARE = [
    "warehouse.config.request_logging_filter.RequestLoggingFilter",
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "warehouse.config.http_filters.RequestSizeLimitFilter",
    "warehouse.config.http_filters.NoStoreFilter",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

# Database: SQLITE_PATH locally, DATABASE_URL (Postgres) when hosted
SQLITE_PATH = os.environ.get("SQLITE_PATH", "").strip()
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()

if SQLITE_PATH or not DATABASE_URL:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": SQLITE_PATH or str(BASE_DIR / "db.sqlite3"),
            "OPTIONS": {"timeout": 20, "transaction_mode": "IMMEDIATE"},
            # A file, not in-memory, so the concurrency tests get real locking between threads
            "TEST": {"NAME": str(BASE_DIR / "test_db.sqlite3")},
        }
    }
else:
    DATABASES = {"default": dj_database_url.parse(DATABASE_URL, conn_max_age=60)}


# Security
AUTH_TOKEN_LIFETIME = timedelta(hours=1)
MAX_REQUEST_BODY_BYTES = 64 * 1024

# Daily cleanup thread in each server process; set false when the host's cron runs `manage.py daily_cleanup`
IN_PROCESS_SCHEDULER = os.environ.get("IN_PROCESS_SCHEDULER", "true").strip().lower() != "false"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["warehouse.security.token_authentication_filter.TokenAuthenticationFilter"],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    # Proxies in front of the app; without this the client IP would be read from a client-sent X-Forwarded-For
    "NUM_PROXIES": 1 if IS_PRODUCTION else 0,
    "EXCEPTION_HANDLER": "warehouse.resources.error_handler.handle_api_exception",
    # Limits per client IP before login and per user after; stops runaway clients and request floods
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": os.environ.get("THROTTLE_ANON_RATE", "120/min"),
        "user": os.environ.get("THROTTLE_USER_RATE", "100/min"),
    },
}

# Shared by all server processes, so throttle counts hold with several workers (table from V4)
CACHES = {"default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache", "LOCATION": "cache_entries"}}

# CORS
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS")
CORS_ALLOW_HEADERS = ["accept", "authorization", "content-type", "idempotency-key", "x-request-id"]
# Response headers the UI may read
CORS_EXPOSE_HEADERS = ["X-Request-Id", "Retry-After", "Idempotent-Replayed"]
if not IS_PRODUCTION:
    # Any local port for the dev server
    CORS_ALLOWED_ORIGIN_REGEXES = [r"^http://(localhost|127\.0\.0\.1)(:\d+)?$"]

# Time
USE_TZ = True
TIME_ZONE = "Asia/Kolkata"
USE_I18N = False

# Hosted
if IS_PRODUCTION:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 3600
    # Hosting platforms often probe health over internal plain HTTP and expect a 200, not a redirect
    SECURE_REDIRECT_EXEMPT = [r"^$", r"^health/$"]

# Logging
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"request_id": {"()": "warehouse.config.request_logging_filter.RequestIdLogFilter"}},
    "formatters": {
        "plain": {"format": "%(asctime)s %(levelname)-5s [%(request_id)s] %(name)s - %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "plain", "filters": ["request_id"]},
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {"django.server": {"level": "ERROR"}, "django.request": {"level": "ERROR"}},
}
