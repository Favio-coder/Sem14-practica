"""Health checks y métricas de catalog-service."""
import time

from django.db import DEFAULT_DB_ALIAS, connections
from django.db.migrations.executor import MigrationExecutor
from django.http import HttpResponse, JsonResponse
from django.views.decorators.http import require_GET
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

_migrations_ok = False


def _check_db():
    start = time.perf_counter()
    try:
        with connections[DEFAULT_DB_ALIAS].cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
        return {"status": "ok", "latency_ms": round((time.perf_counter() - start) * 1000, 1)}
    except Exception as exc:  # noqa: BLE001
        connections[DEFAULT_DB_ALIAS].close()
        return {"status": "error", "error": exc.__class__.__name__}


def _check_migrations():
    global _migrations_ok
    if _migrations_ok:
        return {"status": "ok"}
    try:
        executor = MigrationExecutor(connections[DEFAULT_DB_ALIAS])
        pending = executor.migration_plan(executor.loader.graph.leaf_nodes())
        if pending:
            return {"status": "error", "pending": len(pending)}
        _migrations_ok = True
        return {"status": "ok"}
    except Exception as exc:  # noqa: BLE001
        return {"status": "error", "error": exc.__class__.__name__}


def _check_auth_service():
    """Dependencia: auth-service. Timeout corto y SIN reintentos para no bloquear la sonda."""
    from catalogo.auth import jwks_loaded
    from utils.client import AuthServiceUnavailable, breaker, call_auth_service

    start = time.perf_counter()
    try:
        resp = call_auth_service("/health/live/", timeout=(0.5, 1.0))
        ok = resp.status_code == 200
        return {"status": "ok" if ok else "error", "http_status": resp.status_code,
                "latency_ms": round((time.perf_counter() - start) * 1000, 1), "jwks_cacheado": jwks_loaded()}
    except AuthServiceUnavailable as exc:
        return {"status": "error", "error": str(exc), "jwks_cacheado": jwks_loaded(),
                "circuito": breaker.state if breaker else "closed"}


@require_GET
def live(request):
    """Liveness: el proceso responde. Sin dependencias externas (evita reinicios en cascada)."""
    return JsonResponse({"status": "alive", "service": "catalog-service"})


@require_GET
def ready(request):
    """Readiness: BD accesible + migraciones aplicadas + capacidad de validar JWT
    (clave pública ya cacheada u obtenible desde auth-service)."""
    from catalogo.auth import ensure_keys

    checks = {"database": _check_db()}
    if checks["database"]["status"] == "ok":
        checks["migrations"] = _check_migrations()
    checks["jwt_keys"] = {"status": "ok" if ensure_keys() else "error"}
    ok = all(c["status"] == "ok" for c in checks.values())
    return JsonResponse({"status": "ready" if ok else "not_ready", "checks": checks},
                        status=200 if ok else 503)


@require_GET
def health(request):
    """Health completo: BD, migraciones y dependencia auth-service.
    - healthy (200): todo OK.
    - degraded (200): BD OK pero auth-service no responde; el catálogo público sigue funcionando
      y los JWT se validan con la clave cacheada.
    - unhealthy (503): la BD no responde."""
    checks = {"database": _check_db()}
    if checks["database"]["status"] == "ok":
        checks["migrations"] = _check_migrations()
    checks["auth_service"] = _check_auth_service()
    core_ok = all(checks[k]["status"] == "ok" for k in ("database", "migrations") if k in checks)
    if not core_ok:
        status, code = "unhealthy", 503
    elif checks["auth_service"]["status"] != "ok":
        status, code = "degraded", 200
    else:
        status, code = "healthy", 200
    return JsonResponse({"status": status, "service": "catalog-service", "checks": checks}, status=code)


@require_GET
def metrics(request):
    return HttpResponse(generate_latest(), content_type=CONTENT_TYPE_LATEST)
