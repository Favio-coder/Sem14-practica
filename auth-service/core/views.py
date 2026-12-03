"""Health checks y métricas de auth-service."""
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
    """Una vez aplicadas todas las migraciones, se cachea el resultado."""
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


@require_GET
def live(request):
    """Liveness: el proceso responde. No depende de servicios externos para evitar reinicios en cascada."""
    return JsonResponse({"status": "alive", "service": "auth-service"})


@require_GET
def ready(request):
    """Readiness: solo acepta tráfico si la BD responde y las migraciones están aplicadas."""
    checks = {"database": _check_db()}
    if checks["database"]["status"] == "ok":
        checks["migrations"] = _check_migrations()
    ok = all(c["status"] == "ok" for c in checks.values())
    return JsonResponse({"status": "ready" if ok else "not_ready", "checks": checks},
                        status=200 if ok else 503)


@require_GET
def health(request):
    """Health completo: BD + migraciones + clave de firma JWT cargada."""
    from cuentas.tokens import signing_key_loaded

    checks = {"database": _check_db()}
    if checks["database"]["status"] == "ok":
        checks["migrations"] = _check_migrations()
    checks["jwt_signing_key"] = {"status": "ok" if signing_key_loaded() else "error"}
    ok = all(c["status"] == "ok" for c in checks.values())
    return JsonResponse(
        {"status": "healthy" if ok else "unhealthy", "service": "auth-service", "checks": checks},
        status=200 if ok else 503,
    )


@require_GET
def metrics(request):
    return HttpResponse(generate_latest(), content_type=CONTENT_TYPE_LATEST)
