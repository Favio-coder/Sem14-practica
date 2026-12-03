#!/usr/bin/env python3
"""Crea un cliente demo y un pedido enviando un X-Request-ID fijo, para rastrearlo en los logs.
Uso: python3 pedido_trazado.py BASE_URL REQUEST_ID   (no imprime contraseñas ni el token completo)"""
import json
import secrets
import sys
import urllib.request

base, rid = sys.argv[1].rstrip("/"), sys.argv[2]


def post(path, body, headers=None):
    r = urllib.request.Request(base + path, data=json.dumps(body).encode(), method="POST",
                               headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(r, timeout=10) as resp:
        return resp.status, json.loads(resp.read()), resp.headers


email, pw = f"traza.{secrets.token_hex(3)}@ejemplo.com", secrets.token_urlsafe(14)
_, d, _ = post("/api/auth/registro/", {"nombre": "Cliente Trazado", "email": email, "password": pw})
token = d["token"]
s, d, h = post("/api/catalog/pedidos/", {"items": [{"producto_id": 1, "cantidad": 1}, {"producto_id": 2, "cantidad": 2}]},
               {"Authorization": f"Bearer {token}", "X-Request-ID": rid, "Idempotency-Key": secrets.token_hex(10)})
print(f"POST /api/catalog/pedidos/  -> HTTP {s}  pedido={d['numero']} total=S/{d['total']}")
print(f"X-Request-ID enviado={rid}  devuelto={h.get('X-Request-ID')}")
