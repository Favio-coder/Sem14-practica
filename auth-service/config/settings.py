"""Configuración de auth-service. Todo valor sensible llega por variables de entorno."""
import base64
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


SERVICE_NAME = "auth-service"
SECRET_KEY = env("DJANGO_SECRET_KEY", required=True)
DEBUG = env_bool("DJANGO_DEBUG", False)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "*")

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "corsheaders",
    "cuentas",
]

MIDDLEWARE = [
    "core.middleware.RequestIDMiddleware",      # primero: X-Request-ID, logs y métricas
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
AUTH_USER_MODEL = "cuentas.Usuario"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
APPEND_SLASH = True

# Base de datos PROPIA del servicio (tienda_auth). Sin credenciales por defecto.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": env("DB_HOST", "localhost"),
        "PORT": env("DB_PORT", "5432"),
        "NAME": env("DB_NAME", "tienda_auth"),
        "USER": env("DB_USER", required=True),
        "PASSWORD": env("DB_PASSWORD", required=True),
        "CONN_MAX_AGE": int(env("DB_CONN_MAX_AGE", "60")),
        "CONN_HEALTH_CHECKS": True,
        "OPTIONS": {"connect_timeout": int(env("DB_CONNECT_TIMEOUT", "3")),
                    "application_name": SERVICE_NAME},
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "es"
TIME_ZONE = "America/Lima"
USE_I18N = True
USE_TZ = True

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "auth"}}

# --- JWT (RS256): la clave privada solo existe en este servicio ---
_pk_b64 = env("JWT_PRIVATE_KEY_B64", required=True)
try:
    JWT_PRIVATE_KEY = base64.b64decode(_pk_b64).decode()
except Exception as exc:  # noqa: BLE001
    raise ImproperlyConfigured("JWT_PRIVATE_KEY_B64 no es base64 válido") from exc
JWT_KEY_ID = env("JWT_KEY_ID", "tienda-key-1")
JWT_ISSUER = env("JWT_ISSUER", "tienda-auth")
JWT_AUDIENCE = env("JWT_AUDIENCE", "tienda-api")
JWT_TTL_SECONDS = int(env("JWT_TTL_SECONDS", "3600"))

# --- Rate limiting de login (por IP+email, ventana fija) ---
LOGIN_MAX_FAILURES = int(env("LOGIN_MAX_FAILURES", "5"))
LOGIN_WINDOW_SECONDS = int(env("LOGIN_WINDOW_SECONDS", "60"))
TRUST_X_FORWARDED_FOR = env_bool("TRUST_X_FORWARDED_FOR", False)

# --- CORS: solo el origen del frontend de desarrollo ---
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "http://localhost:5173")
CORS_ALLOW_HEADERS = ["authorization", "content-type", "x-request-id"]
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
    "loggers": {"django.request": {"level": "ERROR"}, "django.server": {"level": "WARNING"}},
}
