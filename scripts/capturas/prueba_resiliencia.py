#!/usr/bin/env python3
"""Prueba de resiliencia: auth-service caído -> catalog-service reintenta con backoff y responde 503;
el catálogo público sigue funcionando (estado 'degraded'); al volver auth-service, el pedido funciona.

Uso: python3 prueba_resiliencia.py BASE_URL REQUEST_ID
Requiere kubectl en PATH. Restaura auth-service a 2 réplicas al terminar (incluso si algo falla).
"""
import json
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request

base, rid = sys.argv[1].rstrip("/"), sys.argv[2]


def http(method, path, body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    h = {"Content-Type": "application/json", **(headers or {})}
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(urllib.request.Request(base + path, data=data, method=method, headers=h), timeout=15) as r:
            return r.status, json.loads(r.read()), r.headers, time.perf_counter() - t0
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"null"), e.headers, time.perf_counter() - t0


def kubectl(*args):
    return subprocess.run(["kubectl", "-n", "tienda", *args], capture_output=True, text=True).stdout.strip()


email, pw = f"resiliencia.{secrets.token_hex(3)}@ejemplo.com", secrets.token_urlsafe(14)
s, d, _, _ = http("POST", "/api/auth/registro/", {"nombre": "Cliente Resiliencia", "email": email, "password": pw})
token = d["token"]
print(f"1) Cliente registrado (HTTP {s}); token obtenido (no se muestra).")
try:
    print("2) " + kubectl("scale", "deployment/auth-service", "--replicas=0"))
    for _ in range(60):
        if not kubectl("get", "pods", "-l", "app=auth-service", "-o", "name"):
            break
        time.sleep(1)
    print("   pods de auth-service:", kubectl("get", "pods", "-l", "app=auth-service", "-o", "name") or "ninguno")

    s, d, _, t = http("GET", "/api/catalog/health/")
    print(f"3) GET /api/catalog/health/ -> HTTP {s} status={d['status']} auth_service={d['checks']['auth_service']['status']}")
    s, d, _, t = http("GET", "/api/catalog/productos/?q=leche")
    print(f"4) GET /api/catalog/productos/?q=leche -> HTTP {s} ({d['total']} resultados): el catálogo público sigue disponible")
    s, d, _, t = http("GET", "/api/catalog/pedidos/", headers={"Authorization": f"Bearer {token}"})
    print(f"5) GET /api/catalog/pedidos/ con JWT -> HTTP {s}: el token se valida con la JWKS cacheada")
    s, d, h, t = http("POST", "/api/catalog/pedidos/", {"items": [{"producto_id": 3, "cantidad": 1}]},
                      {"Authorization": f"Bearer {token}", "X-Request-ID": rid})
    print(f"6) POST /api/catalog/pedidos/ (X-Request-ID={rid}) -> HTTP {s} en {t:.2f}s "
          f"Retry-After={h.get('Retry-After')} codigo={d['error']['codigo']}")
finally:
    print("7) " + kubectl("scale", "deployment/auth-service", "--replicas=2"))
    print("   " + kubectl("rollout", "status", "deployment/auth-service", "--timeout=120s"))
time.sleep(2)
s, d, _, t = http("POST", "/api/catalog/pedidos/", {"items": [{"producto_id": 3, "cantidad": 1}]},
                  {"Authorization": f"Bearer {token}", "X-Request-ID": rid + "-recuperado"})
print(f"8) Reintento del pedido con auth-service disponible -> HTTP {s} pedido={d.get('numero')}")
