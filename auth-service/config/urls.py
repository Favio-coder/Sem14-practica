from django.http import JsonResponse
from django.urls import path

from core import views as core
from cuentas import views as cuentas


def not_found(request, exception=None):
    return JsonResponse({"error": {"codigo": "no_encontrado", "mensaje": "Recurso no encontrado."}}, status=404)


def server_error(request):
    return JsonResponse({"error": {"codigo": "error_interno", "mensaje": "Error interno del servidor."}}, status=500)


handler404 = not_found
handler500 = server_error

urlpatterns = [
    # API pública (expuesta por el Ingress en /api/auth/)
    path("api/auth/registro/", cuentas.registro, name="registro"),
    path("api/auth/login/", cuentas.login, name="login"),
    path("api/auth/me/", cuentas.me, name="me"),
    path("api/auth/jwks/", cuentas.jwks, name="jwks"),
    path("api/auth/health/", core.health, name="health-publico"),
    # Operación (probes de Kubernetes y Prometheus)
    path("health/", core.health, name="health"),
    path("health/live/", core.live, name="live"),
    path("health/ready/", core.ready, name="ready"),
    path("metrics/", core.metrics, name="metrics"),
]
