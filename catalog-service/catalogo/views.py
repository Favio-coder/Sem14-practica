import json
import logging
import math
import re
import secrets
from decimal import Decimal

from django.contrib.postgres.lookups import Unaccent  # noqa: F401  (registra el lookup __unaccent)
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_http_methods
from prometheus_client import Counter

from utils.client import AuthServiceUnavailable, call_auth_service

from .models import Categoria, Pedido, PedidoItem, Producto

logger = logging.getLogger("catalogo")

PEDIDOS = Counter("catalog_pedidos_total", "Pedidos de demostración", ["result"])
BUSQUEDAS = Counter("catalog_busquedas_total", "Búsquedas en el catálogo")

ORDENES = {
    "nombre": ["nombre"],
    "precio_asc": ["precio", "nombre"],
    "precio_desc": ["-precio", "nombre"],
    "relevancia": ["-destacado", "nombre"],
}
_SLUG = re.compile(r"^[a-z0-9-]{1,80}$")
_IDEMPOTENCY = re.compile(r"^[A-Za-z0-9-]{8,64}$")


def error(status, mensaje, codigo, **extra):
    return JsonResponse({"error": {"codigo": codigo, "mensaje": mensaje, **extra}}, status=status)


def _int_param(request, name, default, lo, hi):
    raw = request.GET.get(name)
    if raw in (None, ""):
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"'{name}' debe ser un número entero") from exc
    if not lo <= value <= hi:
        raise ValueError(f"'{name}' debe estar entre {lo} y {hi}")
    return value


@require_GET
def categorias(request):
    qs = Categoria.objects.annotate(n=Count("productos", filter=Q(productos__activo=True))).order_by("orden", "nombre")
    return JsonResponse({"resultados": [c.to_dict(total_productos=c.n) for c in qs]})


@require_GET
def productos(request):
    try:
        pagina = _int_param(request, "pagina", 1, 1, 1000)
        por_pagina = _int_param(request, "por_pagina", 12, 1, 48)
    except ValueError as exc:
        return error(400, str(exc), "parametro_invalido")
    q = request.GET.get("q", "").strip()
    if len(q) > 80:
        return error(400, "La búsqueda admite como máximo 80 caracteres.", "parametro_invalido")
    categoria = request.GET.get("categoria", "").strip()
    if categoria and not _SLUG.match(categoria):
        return error(400, "Categoría inválida.", "parametro_invalido")
    orden = request.GET.get("orden", "relevancia")
    if orden not in ORDENES:
        return error(400, f"'orden' debe ser uno de: {', '.join(ORDENES)}", "parametro_invalido")

    qs = Producto.objects.filter(activo=True).select_related("categoria")
    if categoria:
        if not Categoria.objects.filter(slug=categoria).exists():
            return error(404, "La categoría no existe.", "categoria_no_encontrada")
        qs = qs.filter(categoria__slug=categoria)
    if request.GET.get("destacado") in ("1", "true"):
        qs = qs.filter(destacado=True)
    if request.GET.get("ofertas") in ("1", "true"):
        qs = qs.filter(precio_anterior__isnull=False)
    if q:
        BUSQUEDAS.inc()
        for palabra in q.split()[:5]:
            qs = qs.filter(Q(nombre__unaccent__icontains=palabra)
                           | Q(descripcion__unaccent__icontains=palabra)
                           | Q(categoria__nombre__unaccent__icontains=palabra))
    total = qs.count()
    paginas = max(1, math.ceil(total / por_pagina))
    inicio = (pagina - 1) * por_pagina
    items = qs.order_by(*ORDENES[orden])[inicio:inicio + por_pagina]
    return JsonResponse({
        "resultados": [p.to_dict() for p in items],
        "total": total, "pagina": pagina, "paginas": paginas, "por_pagina": por_pagina,
    })


@require_GET
def producto_detalle(request, slug):
    p = Producto.objects.select_related("categoria").filter(slug=slug, activo=True).first()
    if p is None:
        return error(404, "Producto no encontrado.", "producto_no_encontrado")
    return JsonResponse(p.to_dict())


def _parse_items(request):
    if request.content_type != "application/json":
        raise ValueError("Content-Type debe ser application/json")
    try:
        data = json.loads(request.body or b"{}")
    except json.JSONDecodeError as exc:
        raise ValueError("JSON inválido") from exc
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list) or not 1 <= len(items) <= 40:
        raise ValueError("'items' debe ser una lista de 1 a 40 productos")
    cantidades = {}
    for it in items:
        if not isinstance(it, dict):
            raise ValueError("Cada item debe ser un objeto {producto_id, cantidad}")
        pid, cant = it.get("producto_id"), it.get("cantidad")
        if not isinstance(pid, int) or not isinstance(cant, int) or isinstance(cant, bool):
            raise ValueError("producto_id y cantidad deben ser enteros")
        if not 1 <= cant <= 50:
            raise ValueError("La cantidad por producto debe estar entre 1 y 50")
        cantidades[pid] = cantidades.get(pid, 0) + cant
    return cantidades


def _numero_pedido():
    return f"PD-{timezone.localdate():%Y%m%d}-{secrets.token_hex(3).upper()}"


@csrf_exempt
@require_http_methods(["GET", "POST"])
def pedidos(request):
    """Ruta protegida por JWTAuthMiddleware (request.jwt_claims siempre presente aquí)."""
    claims = request.jwt_claims
    cliente_id = str(claims["sub"])

    if request.method == "GET":
        qs = Pedido.objects.filter(cliente_id=cliente_id).prefetch_related("items")[:20]
        return JsonResponse({"resultados": [p.to_dict() for p in qs]})

    try:
        cantidades = _parse_items(request)
    except ValueError as exc:
        PEDIDOS.labels("invalido").inc()
        return error(400, str(exc), "solicitud_invalida")

    idem = request.headers.get("Idempotency-Key", "")
    if idem and not _IDEMPOTENCY.match(idem):
        return error(400, "Idempotency-Key inválida.", "solicitud_invalida")
    if idem:
        previo = Pedido.objects.filter(cliente_id=cliente_id, idempotency_key=idem).first()
        if previo:
            return JsonResponse(previo.to_dict(), status=200)

    # Comunicación inter-servicio: se confirma la identidad con auth-service
    # (timeout + retries + X-Request-ID propagado).
    try:
        resp = call_auth_service("/api/auth/me/", authorization=request.headers.get("Authorization"))
    except AuthServiceUnavailable:
        PEDIDOS.labels("auth_no_disponible").inc()
        r = error(503, "El servicio de autenticación no está disponible. Intenta en unos segundos.",
                  "auth_no_disponible")
        r["Retry-After"] = "5"
        return r
    if resp.status_code == 401:
        return error(401, "Tu sesión ya no es válida. Inicia sesión otra vez.", "sesion_invalida")
    if resp.status_code != 200:
        return error(502, "Respuesta inesperada de auth-service.", "auth_respuesta_invalida")
    usuario = resp.json()["usuario"]

    try:
        with transaction.atomic():
            # Bloqueo pesimista: dos pedidos simultáneos no pueden vender el mismo stock.
            prods = {p.pk: p for p in Producto.objects.select_for_update().filter(pk__in=cantidades, activo=True)}
            faltantes = [pid for pid in cantidades if pid not in prods]
            if faltantes:
                return error(404, "Algunos productos ya no existen.", "producto_no_encontrado", ids=faltantes)
            sin_stock = [{"producto_id": pid, "nombre": prods[pid].nombre, "stock": prods[pid].stock}
                         for pid, cant in cantidades.items() if prods[pid].stock < cant]
            if sin_stock:
                PEDIDOS.labels("sin_stock").inc()
                return error(409, "No hay stock suficiente para algunos productos.", "stock_insuficiente",
                             productos=sin_stock)
            total = sum((prods[pid].precio * cant for pid, cant in cantidades.items()), Decimal("0"))
            pedido = Pedido.objects.create(
                numero=_numero_pedido(), cliente_id=cliente_id, cliente_nombre=usuario["nombre"],
                cliente_email=usuario["email"], total=total, idempotency_key=idem,
                request_id=getattr(request, "request_id", ""),
            )
            for pid, cant in cantidades.items():
                p = prods[pid]
                PedidoItem.objects.create(pedido=pedido, producto=p, nombre=p.nombre,
                                          precio_unitario=p.precio, cantidad=cant)
                p.stock -= cant
                p.save(update_fields=["stock", "actualizado"])
    except IntegrityError:
        previo = Pedido.objects.filter(cliente_id=cliente_id, idempotency_key=idem).first()
        if previo:
            return JsonResponse(previo.to_dict(), status=200)
        raise
    PEDIDOS.labels("ok").inc()
    logger.info("pedido demo creado numero=%s cliente_id=%s items=%s total=%s",
                pedido.numero, cliente_id, len(cantidades), total)
    return JsonResponse(pedido.to_dict(), status=201)
