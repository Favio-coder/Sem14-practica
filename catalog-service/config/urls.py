from django.http import JsonResponse
from django.urls import path

from catalogo import views as catalogo
from core import views as core


def not_found(request, exception=None):
    return JsonResponse({"error": {"codigo": "no_encontrado", "mensaje": "Recurso no encontrado."}}, status=404)


def server_error(request):
    return JsonResponse({"error": {"codigo": "error_interno", "mensaje": "Error interno del servidor."}}, status=500)


handler404 = not_found
handler500 = server_error

urlpatterns = [
    # API (expuesta por el Ingress en /api/catalog/)
    path("api/catalog/categorias/", catalogo.categorias, name="categorias"),
    path("api/catalog/productos/", catalogo.productos, name="productos"),
    path("api/catalog/productos/<slug:slug>/", catalogo.producto_detalle, name="producto"),
    path("api/catalog/pedidos/", catalogo.pedidos, name="pedidos"),          # protegido (JWT)
    path("api/catalog/health/", core.health, name="health-publico"),
    # Operación
    path("health/", core.health, name="health"),
    path("health/live/", core.live, name="live"),
    path("health/ready/", core.ready, name="ready"),
    path("metrics/", core.metrics, name="metrics"),
]
