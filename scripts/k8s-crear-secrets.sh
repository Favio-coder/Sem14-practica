#!/usr/bin/env bash
# Crea/actualiza los Secrets de Kubernetes a partir de .env (ignorado por Git).
# - Cada servicio recibe SOLO sus propias credenciales (segregación).
# - Los valores viajan por descriptores de archivo (<(...)), no por argumentos de línea de
#   comandos ni archivos temporales, y nunca se imprimen.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ -f .env ]] || { echo "Falta .env (python3 scripts/generar_env.py)"; exit 1; }
set -a; source .env; set +a
KUBECTL=${KUBECTL:-"minikube kubectl --"}

$KUBECTL apply -f k8s/00-namespace.yaml >/dev/null

$KUBECTL -n tienda create secret generic auth-secret --dry-run=client -o yaml \
  --from-env-file=<(printf 'DB_USER=%s\nDB_PASSWORD=%s\nDJANGO_SECRET_KEY=%s\nJWT_PRIVATE_KEY_B64=%s\n' \
      "$AUTH_DB_USER" "$AUTH_DB_PASSWORD" "$AUTH_DJANGO_SECRET_KEY" "$JWT_PRIVATE_KEY_B64") \
  | $KUBECTL apply -f -

$KUBECTL -n tienda create secret generic catalog-secret --dry-run=client -o yaml \
  --from-env-file=<(printf 'DB_USER=%s\nDB_PASSWORD=%s\nDJANGO_SECRET_KEY=%s\n' \
      "$CATALOG_DB_USER" "$CATALOG_DB_PASSWORD" "$CATALOG_DJANGO_SECRET_KEY") \
  | $KUBECTL apply -f -

echo "Secrets creados (solo se muestran las claves):"
$KUBECTL -n tienda get secret auth-secret catalog-secret -o go-template='{{range .items}}{{.metadata.name}}: {{range $k, $v := .data}}{{$k}} {{end}}{{"\n"}}{{end}}'
