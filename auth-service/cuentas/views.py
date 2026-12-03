import json
import logging
import re

import jwt
from django.conf import settings
from django.contrib.auth import authenticate, password_validation
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST
from prometheus_client import Counter

from .models import Usuario
from .tokens import decode_token, issue_token, public_jwk

logger = logging.getLogger("cuentas")

LOGINS = Counter("auth_logins_total", "Intentos de login", ["result"])
REGISTROS = Counter("auth_registros_total", "Registros de clientes", ["result"])
TOKENS_VALIDADOS = Counter("auth_token_validations_total", "Validaciones de token en /me", ["result"])


def error(status, mensaje, codigo, **extra):
    return JsonResponse({"error": {"codigo": codigo, "mensaje": mensaje, **extra}}, status=status)


def _json_body(request):
    if request.content_type != "application/json":
        raise ValueError("Content-Type debe ser application/json")
    try:
        data = json.loads(request.body or b"{}")
    except json.JSONDecodeError as exc:
        raise ValueError("JSON inválido") from exc
    if not isinstance(data, dict):
        raise ValueError("Se esperaba un objeto JSON")
    return data


def _client_ip(request):
    if settings.TRUST_X_FORWARDED_FOR:
        fwd = request.headers.get("X-Forwarded-For", "")
        if fwd:
            return fwd.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "desconocida")


def _mask_email(email: str) -> str:
    user, _, domain = email.partition("@")
    return (user[:2] + "***@" + domain) if domain else "***"


def _token_response(user, status=200):
    token, ttl = issue_token(user)
    return JsonResponse(
        {"token": token, "token_type": "Bearer", "expires_in": ttl, "usuario": user.to_public_dict()},
        status=status,
    )


@csrf_exempt
@require_POST
def registro(request):
    try:
        data = _json_body(request)
    except ValueError as exc:
        return error(400, str(exc), "solicitud_invalida")

    nombre = str(data.get("nombre", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    campos = {}
    if not (2 <= len(nombre) <= 120) or not re.match(r"^[\wÁÉÍÓÚÜÑáéíóúüñ .'-]+$", nombre):
        campos["nombre"] = "Ingresa tu nombre (2 a 120 caracteres, solo letras y espacios)."
    try:
        validate_email(email)
    except ValidationError:
        campos["email"] = "Ingresa un email válido."
    if not campos.get("email"):
        try:
            password_validation.validate_password(password, Usuario(email=email, nombre=nombre))
        except ValidationError as exc:
            campos["password"] = " ".join(exc.messages)
    if campos:
        REGISTROS.labels("invalido").inc()
        return error(400, "Revisa los datos del formulario.", "validacion", campos=campos)

    try:
        user = Usuario.objects.create_user(email=email, password=password, nombre=nombre)
    except IntegrityError:
        REGISTROS.labels("duplicado").inc()
        return error(409, "Ya existe una cuenta con ese email.", "email_registrado",
                     campos={"email": "Ya existe una cuenta con ese email."})
    REGISTROS.labels("ok").inc()
    logger.info("registro ok user_id=%s email=%s", user.pk, _mask_email(email))
    return _token_response(user, status=201)


@csrf_exempt
@require_POST
def login(request):
    try:
        data = _json_body(request)
    except ValueError as exc:
        return error(400, str(exc), "solicitud_invalida")
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    if not email or not password:
        return error(400, "Email y contraseña son obligatorios.", "validacion")

    key = f"login-fail:{_client_ip(request)}:{email}"
    failures = cache.get(key, 0)
    if failures >= settings.LOGIN_MAX_FAILURES:
        LOGINS.labels("bloqueado").inc()
        logger.warning("login bloqueado por rate limit email=%s", _mask_email(email))
        resp = error(429, "Demasiados intentos fallidos. Espera un minuto e inténtalo de nuevo.",
                     "demasiados_intentos")
        resp["Retry-After"] = str(settings.LOGIN_WINDOW_SECONDS)
        return resp

    user = authenticate(request, email=email, password=password)
    if user is None or not user.is_active:
        if cache.add(key, 1, settings.LOGIN_WINDOW_SECONDS) is False:
            try:
                cache.incr(key)
            except ValueError:
                cache.set(key, 1, settings.LOGIN_WINDOW_SECONDS)
        LOGINS.labels("fallido").inc()
        logger.info("login fallido email=%s", _mask_email(email))
        return error(401, "Email o contraseña incorrectos.", "credenciales_invalidas")

    cache.delete(key)
    LOGINS.labels("ok").inc()
    logger.info("login ok user_id=%s", user.pk)
    return _token_response(user)


@require_GET
def me(request):
    """Devuelve la identidad del portador del token. Usado por el frontend y por catalog-service."""
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer ") or len(header) < 20:
        TOKENS_VALIDADOS.labels("ausente").inc()
        return error(401, "Falta el token Bearer.", "token_ausente")
    try:
        claims = decode_token(header[7:].strip())
    except jwt.ExpiredSignatureError:
        TOKENS_VALIDADOS.labels("expirado").inc()
        return error(401, "El token expiró. Inicia sesión otra vez.", "token_expirado")
    except jwt.InvalidTokenError:
        TOKENS_VALIDADOS.labels("invalido").inc()
        return error(401, "Token inválido.", "token_invalido")
    user = Usuario.objects.filter(pk=claims["sub"], is_active=True).first()
    if user is None:
        TOKENS_VALIDADOS.labels("usuario_inexistente").inc()
        return error(401, "El usuario del token ya no existe.", "usuario_inexistente")
    TOKENS_VALIDADOS.labels("ok").inc()
    logger.info("identidad validada user_id=%s", user.pk)
    return JsonResponse({"usuario": user.to_public_dict(), "token": {"exp": claims["exp"], "scope": claims.get("scope")}})


@require_GET
def jwks(request):
    """Clave pública (JWKS) para que otros servicios validen firmas sin conocer la clave privada."""
    resp = JsonResponse({"keys": [public_jwk()]})
    resp["Cache-Control"] = "public, max-age=300"
    return resp
