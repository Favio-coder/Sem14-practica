#!/usr/bin/env python3
"""Genera .env a partir de .env.example con secretos aleatorios.

- No sobrescribe un .env existente (usa --force bajo tu responsabilidad).
- No imprime ningún secreto.
- Requiere `openssl` para generar la clave RSA del JWT.
"""
import base64
import secrets
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / ".env.example"
TARGET = ROOT / ".env"

RANDOM_KEYS = {
    "AUTH_DB_PASSWORD": lambda: secrets.token_urlsafe(24),
    "CATALOG_DB_PASSWORD": lambda: secrets.token_urlsafe(24),
    "AUTH_DJANGO_SECRET_KEY": lambda: secrets.token_urlsafe(48),
    "CATALOG_DJANGO_SECRET_KEY": lambda: secrets.token_urlsafe(48),
}


def rsa_private_key_b64() -> str:
    pem = subprocess.run(
        ["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048"],
        check=True, capture_output=True,
    ).stdout
    return base64.b64encode(pem).decode()


def main() -> int:
    if TARGET.exists() and "--force" not in sys.argv:
        print(".env ya existe; no se modifica (usa --force para regenerarlo).")
        return 0
    overrides = {k: fn() for k, fn in RANDOM_KEYS.items()}
    overrides["JWT_PRIVATE_KEY_B64"] = rsa_private_key_b64()
    # El superusuario se toma del propio contenedor (variable POSTGRES_USER), sin leer contraseñas.
    try:
        env = subprocess.run(
            ["docker", "inspect", "product_service-db-1", "--format",
             "{{range .Config.Env}}{{println .}}{{end}}"],
            check=True, capture_output=True, text=True,
        ).stdout
        for line in env.splitlines():
            if line.startswith("POSTGRES_USER="):
                overrides["PG_ADMIN_USER"] = line.split("=", 1)[1]
    except (OSError, subprocess.CalledProcessError):
        pass

    lines = []
    for line in EXAMPLE.read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key = line.split("=", 1)[0]
            if key in overrides:
                line = f"{key}={overrides[key]}"
        lines.append(line)
    TARGET.write_text("\n".join(lines) + "\n")
    TARGET.chmod(0o600)
    print(f".env generado en {TARGET} (permisos 600). Secretos no mostrados.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
