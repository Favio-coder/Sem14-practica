#!/usr/bin/env python3
"""Cliente de validación end-to-end de la tienda (solo librería estándar).

Uso:
  python3 scripts/cliente_demo.py                       # Kubernetes vía Ingress (http://192.168.49.2)
  python3 scripts/cliente_demo.py http://localhost:8088 # docker compose (nginx de la web)

Flujo: registro -> login (JWT) -> /me -> catálogo público -> ruta protegida sin token (401)
-> token inválido (401) -> con token (200) -> pedido demo (201, catálogo llama a auth con el mismo
X-Request-ID) -> fuerza 429 en login -> manejo de 503 con reintentos y backoff.

Nunca imprime contraseñas ni tokens completos.
"""
import json
import secrets
import sys
import time
import urllib.error
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://192.168.49.2").rstrip("/")
TIMEOUT = 8
resultados = []


def req(method, path, body=None, token=None, headers=None, retries_503=3):
    """Petición con timeout, X-Request-ID y reintentos con backoff ante 503/502/504 (respeta Retry-After)."""
    rid = secrets.token_hex(16)
    h = {"Accept": "application/json", "X-Request-ID": rid, **(headers or {})}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    if token:
        h["Authorization"] = f"Bearer {token}"
    for intento in range(retries_503 + 1):
        r = urllib.request.Request(BASE + path, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(r, timeout=TIMEOUT) as resp:
                return resp.status, json.loads(resp.read() or b"null"), dict(resp.headers), rid
        except urllib.error.HTTPError as e:
            payload = json.loads(e.read() or b"null") if e.headers.get_content_type() == "application/json" else None
            if e.code in (502, 503, 504) and intento < retries_503 and method == "GET":
                espera = float(e.headers.get("Retry-After", 0.5 * 2 ** intento))
                print(f"   ↻ {e.code} en {path}: reintento {intento + 1}/{retries_503} en {espera:.1f}s")
                time.sleep(min(espera, 5))
                continue
            return e.code, payload, dict(e.headers), rid
        except (urllib.error.URLError, TimeoutError) as e:
            if intento < retries_503:
                time.sleep(0.5 * 2 ** intento)
                continue
            return 0, {"error": str(e)}, {}, rid


def check(nombre, ok, detalle=""):
    resultados.append((nombre, ok))
    print(f"{'PASS' if ok else 'FAIL'}  {nombre}{(' — ' + detalle) if detalle else ''}")


def mask(token):
    return f"{token[:12]}…{token[-6:]} ({len(token)} caracteres)"


def main():
    print(f"== Validando tienda en {BASE} ==\n")
    email = f"demo.{secrets.token_hex(4)}@ejemplo.com"
    password = secrets.token_urlsafe(14)  # aleatoria, nunca se imprime

    s, d, h, rid = req("POST", "/api/auth/registro/", {"nombre": "Cliente Demo", "email": email, "password": password})
    check("Registro de cliente (201)", s == 201, f"email={email[:7]}***")

    s, d, h, rid = req("POST", "/api/auth/login/", {"email": email, "password": password})
    token = (d or {}).get("token", "")
    check("Login emite JWT (200)", s == 200 and token.count(".") == 2,
          f"token={mask(token)} tipo={(d or {}).get('token_type')} expira_en={(d or {}).get('expires_in')}s")

    s, d, h, rid = req("GET", "/api/auth/me/", token=token)
    check("auth /me con JWT (200)", s == 200 and d["usuario"]["email"] == email)

    s, d, h, rid = req("GET", "/api/catalog/categorias/")
    check("Catálogo: categorías públicas (200)", s == 200 and len(d["resultados"]) > 0,
          f"{len((d or {}).get('resultados', []))} categorías")

    s, d, h, rid = req("GET", "/api/catalog/productos/?q=arroz")
    prods = (d or {}).get("resultados", [])
    check("Catálogo: búsqueda 'arroz' (200)", s == 200 and len(prods) > 0,
          ", ".join(f"{p['nombre']} S/{p['precio']} stock={p['stock']}" for p in prods[:2]))

    s, d, h, rid = req("GET", "/api/catalog/pedidos/")
    check("Ruta protegida SIN token -> 401", s == 401, f"codigo={(d or {}).get('error', {}).get('codigo')}")

    s, d, h, rid = req("GET", "/api/catalog/pedidos/", token=token[:-4] + "abcd")
    check("Ruta protegida con token ALTERADO -> 401", s == 401, f"codigo={(d or {}).get('error', {}).get('codigo')}")

    s, d, h, rid = req("GET", "/api/catalog/pedidos/", token=token)
    check("Ruta protegida CON token válido -> 200", s == 200)

    if prods:
        s, d, h, rid = req("POST", "/api/catalog/pedidos/", {"items": [{"producto_id": prods[0]["id"], "cantidad": 1}]},
                           token=token, headers={"Idempotency-Key": secrets.token_hex(12)})
        check("Pedido demo (201) — catalog llama a auth /me", s == 201,
              f"numero={(d or {}).get('numero')} X-Request-ID={h.get('X-Request-ID') or h.get('x-request-id')}")
        print(f"   ↳ Busca este X-Request-ID en los logs de AMBOS servicios: {rid}")

    # 429: el login bloquea tras 5 intentos fallidos por IP+email en la ventana (contador por pod).
    estado = None
    for i in range(1, 25):
        s, d, h, _ = req("POST", "/api/auth/login/", {"email": email, "password": "incorrecta-" + str(i)})
        if s == 429:
            estado = (i, h.get("Retry-After") or h.get("retry-after"))
            break
    check("Rate limit de login -> 429", estado is not None,
          f"tras {estado[0]} intentos, Retry-After={estado[1]}s" if estado else "no se obtuvo 429")

    # 503: el cliente reintenta con backoff. Se informa del estado real del health público.
    s, d, h, rid = req("GET", "/api/catalog/health/")
    check("Health del catálogo (200 healthy/degraded; 503 se reintenta)", s in (200, 503),
          f"status={(d or {}).get('status')} auth={(d or {}).get('checks', {}).get('auth_service', {}).get('status')}")

    total = len(resultados)
    ok = sum(1 for _, r in resultados if r)
    print(f"\n== {ok}/{total} validaciones OK ==")
    return 0 if ok == total else 1


if __name__ == "__main__":
    sys.exit(main())
