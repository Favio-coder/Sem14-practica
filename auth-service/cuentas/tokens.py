"""Emisión y validación de JWT RS256. La clave privada nunca sale de este servicio."""
import json
import time
import uuid
from functools import lru_cache

import jwt
from cryptography.hazmat.primitives import serialization
from django.conf import settings
from jwt.algorithms import RSAAlgorithm

ALGORITHM = "RS256"


@lru_cache(maxsize=1)
def _private_key():
    return serialization.load_pem_private_key(settings.JWT_PRIVATE_KEY.encode(), password=None)


def signing_key_loaded() -> bool:
    try:
        _private_key()
        return True
    except Exception:  # noqa: BLE001
        return False


@lru_cache(maxsize=1)
def public_jwk() -> dict:
    jwk = json.loads(RSAAlgorithm.to_jwk(_private_key().public_key()))
    jwk.update({"kid": settings.JWT_KEY_ID, "alg": ALGORITHM, "use": "sig"})
    return jwk


def issue_token(user) -> tuple[str, int]:
    now = int(time.time())
    ttl = settings.JWT_TTL_SECONDS
    payload = {
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
        "sub": str(user.pk),
        "email": user.email,
        "name": user.nombre,
        "scope": "cliente",
        "iat": now,
        "nbf": now,
        "exp": now + ttl,
        "jti": uuid.uuid4().hex,
    }
    token = jwt.encode(payload, _private_key(), algorithm=ALGORITHM,
                       headers={"kid": settings.JWT_KEY_ID})
    return token, ttl


def decode_token(token: str) -> dict:
    """Lanza jwt.InvalidTokenError (o subclase) si el token no es válido."""
    return jwt.decode(
        token,
        _private_key().public_key(),
        algorithms=[ALGORITHM],
        audience=settings.JWT_AUDIENCE,
        issuer=settings.JWT_ISSUER,
        options={"require": ["exp", "iat", "sub", "iss", "aud"]},
        leeway=10,
    )
