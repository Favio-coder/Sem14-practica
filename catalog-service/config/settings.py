"""Configuración de catalog-service. Todo valor sensible llega por variables de entorno."""
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def env(name, default=None, required=False):
    value = os.getenv(name, default)
    if required and not value:
        raise ImproperlyConfigured(f"Falta la variable de entorno {name}")
    return value


def env_bool(name, default=False):
    return str(os.getenv(name, str(default))).lower() in {"1", "true", "yes", "si", "sí"}


def env_list(name, default=""):
    return [x.strip() for x in os.getenv(name, default).split(",") if x.strip()]


SERVICE_NAME = "catalog-service"
SECRET_KEY = env("DJANGO_SECRET_KEY", required=True)
DEBUG = env_bool("DJANGO_DEBUG", False)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "*")

INSTALLED_APPS = [
    "django.contrib.postgres",   # búsqueda sin tildes (unaccent)
    "corsheaders",
    "catalogo",
]

MIDDLEWARE = [
    "core.middleware.RequestIDMiddleware",      # X-Request-ID, logs y métricas
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "core.middleware.RateLimitMiddleware",      # 429 por IP
    "catalogo.auth.JWTAuthMiddleware",          # 401 en rutas protegidas
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Base de datos PROPIA del servicio (tienda_catalogo). Sin credenciales por defecto.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": env("DB_HOST", "localhost"),
        "PORT": env("DB_PORT", "5432"),
        "NAME": env("DB_NAME", "tienda_catalogo"),
        "USER": env("DB_USER", required=True),
        "PASSWORD": env("DB_PASSWORD", required=True),
        "CONN_MAX_AGE": int(env("DB_CONN_MAX_AGE", "60")),
        "CONN_HEALTH_CHECKS": True,
        "OPTIONS": {"connect_timeout": int(env("DB_CONNECT_TIMEOUT", "3")),
                    "application_name": SERVICE_NAME},
    }
}

LANGUAGE_CODE = "es"
TIME_ZONE = "America/Lima"
USE_I18N = True
USE_TZ = True

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "catalog"}}

# --- Dependencia: auth-service (DNS interno de Kubernetes / nombre de servicio en compose) ---
AUTH_SERVICE_URL = env("AUTH_SERVICE_URL", "http://auth-service:8000").rstrip("/")
AUTH_CONNECT_TIMEOUT = float(env("AUTH_CONNECT_TIMEOUT", "1.0"))
AUTH_READ_TIMEOUT = float(env("AUTH_READ_TIMEOUT", "2.0"))
AUTH_MAX_RETRIES = int(env("AUTH_MAX_RETRIES", "3"))
AUTH_BACKOFF_FACTOR = float(env("AUTH_BACKOFF_FACTOR", "0.3"))
AUTH_CIRCUIT_FAILURES = int(env("AUTH_CIRCUIT_FAILURES", "5"))
AUTH_CIRCUIT_OPEN_SECONDS = int(env("AUTH_CIRCUIT_OPEN_SECONDS", "15"))
JWKS_CACHE_SECONDS = int(env("JWKS_CACHE_SECONDS", "600"))

# --- Validación JWT (solo clave pública, obtenida desde auth-service) ---
JWT_ISSUER = env("JWT_ISSUER", "tienda-auth")
JWT_AUDIENCE = env("JWT_AUDIENCE", "tienda-api")
JWT_PROTECTED_PREFIXES = ["/api/catalog/pedidos/"]

# --- Rate limiting por IP (por pod) ---
RATE_LIMIT_PER_MINUTE = int(env("RATE_LIMIT_PER_MINUTE", "300"))
TRUST_X_FORWARDED_FOR = env_bool("TRUST_X_FORWARDED_FOR", False)

# --- CORS: solo el origen del frontend de desarrollo ---
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "http://localhost:5173")
CORS_ALLOW_HEADERS = ["authorization", "content-type", "x-request-id", "idempotency-key"]
CORS_EXPOSE_HEADERS = ["x-request-id", "retry-after"]

SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"request_id": {"()": "core.logging.RequestIDFilter"}},
    "formatters": {
        "plain": {
            "format": "%(asctime)s %(levelname)s service=" + SERVICE_NAME
                      + " request_id=%(request_id)s logger=%(name)s %(message)s",
        }
    },
    "handlers": {
        "stdout": {"class": "logging.StreamHandler", "formatter": "plain", "filters": ["request_id"]}
    },
    "root": {"handlers": ["stdout"], "level": env("LOG_LEVEL", "INFO")},
    "loggers": {"django.request": {"level": "ERROR"}, "urllib3": {"level": "WARNING"}},
}
