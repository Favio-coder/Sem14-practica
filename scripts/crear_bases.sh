#!/usr/bin/env bash
# Crea (solo si NO existen) los roles y bases tienda_auth / tienda_catalogo
# dentro del PostgreSQL existente. No modifica ni borra bases existentes,
# no cambia la configuración del contenedor y no imprime contraseñas.
# El SQL se envía por stdin a `docker exec -i ... psql` (socket local del contenedor).
set -euo pipefail
cd "$(dirname "$0")/.."
[[ -f .env ]] || { echo "Falta .env (ejecuta: python3 scripts/generar_env.py)"; exit 1; }
set -a; source .env; set +a

: "${PG_CONTAINER:?}" "${PG_ADMIN_USER:?}"

python3 - <<'PY' | docker exec -i "$PG_CONTAINER" psql -U "$PG_ADMIN_USER" -d postgres -v ON_ERROR_STOP=1 -q
import os
def lit(s):  # literal SQL seguro
    return "'" + s.replace("'", "''") + "'"
for prefix in ("AUTH", "CATALOG"):
    db, user, pw = os.environ[f"{prefix}_DB_NAME"], os.environ[f"{prefix}_DB_USER"], os.environ[f"{prefix}_DB_PASSWORD"]
    # Rol: se crea solo si no existe (si existe, no se toca).
    print(f"SELECT format('CREATE ROLE %I LOGIN PASSWORD %L', {lit(user)}, {lit(pw)}) "
          f"WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = {lit(user)}) \\gexec")
    # Base: se crea solo si no existe, con el rol de la aplicación como dueño.
    print(f"SELECT format('CREATE DATABASE %I OWNER %I', {lit(db)}, {lit(user)}) "
          f"WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = {lit(db)}) \\gexec")
    # Aislamiento: solo el dueño puede conectarse a SU base (afecta únicamente a la base nueva).
    print(f"SELECT format('REVOKE CONNECT, TEMPORARY ON DATABASE %I FROM PUBLIC', {lit(db)}) \\gexec")
    print(f"SELECT format('GRANT CONNECT ON DATABASE %I TO %I', {lit(db)}, {lit(user)}) \\gexec")
PY

echo "Bases y roles del proyecto verificados:"
docker exec "$PG_CONTAINER" psql -U "$PG_ADMIN_USER" -d postgres -Atc \
  "SELECT d.datname || ' (dueño: ' || r.rolname || ')' FROM pg_database d JOIN pg_roles r ON r.oid = d.datdba WHERE d.datname IN ('${AUTH_DB_NAME}','${CATALOG_DB_NAME}') ORDER BY 1;"
