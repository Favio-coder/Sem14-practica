"""Validación de JWT RS256 en catalog-service.

La clave pública se obtiene de auth-service (/api/auth/jwks/) mediante el cliente con
retries/timeout y se cachea en memoria. Si auth-service cae, los tokens se siguen
validando con la clave cacheada. catalog-service NO puede emitir tokens.
"""
import logging
import threading
import time

import jwt
from django.conf import settings
from django.http import JsonResponse

from utils.client import AuthServiceUnavailable, call_auth_service

logger = logging.getLogger("jwt")

_keys: dict[str, object] = {}
_fetched_at = 0.0
_lock = threading.Lock()


def _refresh_keys(force=False):
    global _keys, _fetched_at
    with _lock:
        fresh = time.monotonic() - _fetched_at < settings.JWKS_CACHE_SECONDS
        recently = time.monotonic() - _fetched_at < 30
        if _keys and (fresh and not force or recently):
            return
        resp = call_auth_service("/api/auth/jwks/")
        if resp.status_code != 200:
            raise AuthServiceUnavailable(f"JWKS HTTP {resp.status_code}")
        keys = {}
        for k in resp.json().get("keys", []):
            if k.get("kty") == "RSA" and k.get("kid"):
                keys[k["kid"]] = jwt.PyJWK(k, algorithm="RS256").key
        if not keys:
            raise AuthServiceUnavailable("JWKS vacío")
        _keys, _fetched_at = keys, time.monotonic()
        logger.info("JWKS actualizado desde auth-service kids=%s", ",".join(keys))


def jwks_loaded() -> bool:
    return bool(_keys)


def ensure_keys() -> bool:
    try:
        _refresh_keys()
        return True
    except AuthServiceUnavailable:
        return bool(_keys)


def decode(token: str) -> dict:
    header = jwt.get_unverified_header(token)
    if header.get("alg") != "RS256":
        raise jwt.InvalidAlgorithmError("Algoritmo no permitido")
    kid = header.get("kid")
    try:
        _refresh_keys()
    except AuthServiceUnavailable:
        if not _keys:
            raise
    if kid not in _keys:
        _refresh_keys(force=True)  # rotación de clave: se reintenta una vez
    key = _keys.get(kid)
    if key is None:
        raise jwt.InvalidKeyError("kid desconocido")
    return jwt.decode(token, key, algorithms=["RS256"], audience=settings.JWT_AUDIENCE,
                      issuer=settings.JWT_ISSUER,
                      options={"require": ["exp", "iat", "sub", "iss", "aud"]}, leeway=10)


def _unauthorized(mensaje, codigo):
    resp = JsonResponse({"error": {"codigo": codigo, "mensaje": mensaje}}, status=401)
    resp["WWW-Authenticate"] = 'Bearer realm="tienda"'
    return resp


class JWTAuthMiddleware:
    """Exige 'Authorization: Bearer <jwt>' en las rutas protegidas; en las públicas es opcional."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.jwt_claims = None
        protected = any(request.path.startswith(p) for p in settings.JWT_PROTECTED_PREFIXES)
        if request.method == "OPTIONS":
            return self.get_response(request)
        header = request.headers.get("Authorization", "")
        if not header:
            if protected:
                return _unauthorized("Debes iniciar sesión (falta el token Bearer).", "token_ausente")
            return self.get_response(request)
        if not header.startswith("Bearer "):
            return _unauthorized("Formato de Authorization inválido.", "token_invalido")
        try:
            request.jwt_claims = decode(header[7:].strip())
        except jwt.ExpiredSignatureError:
            return _unauthorized("El token expiró. Inicia sesión otra vez.", "token_expirado")
        except jwt.InvalidTokenError:
            return _unauthorized("Token inválido.", "token_invalido")
        except AuthServiceUnavailable:
            resp = JsonResponse({"error": {"codigo": "auth_no_disponible",
                                           "mensaje": "No se puede validar la sesión ahora. Intenta en unos segundos."}},
                                status=503)
            resp["Retry-After"] = "5"
            return resp
        return self.get_response(request)
