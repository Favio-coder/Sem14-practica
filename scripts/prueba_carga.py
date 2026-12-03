#!/usr/bin/env python3
"""Carga ligera para validar rollouts/escalado sin downtime (solo librería estándar).

Uso: python3 scripts/prueba_carga.py [BASE_URL] [segundos] [peticiones_por_segundo]
Alterna peticiones a la web (/) y al catálogo (/api/catalog/productos/) y cuenta códigos HTTP.
Cualquier código distinto de 200 (o error de conexión) se reporta como fallo.
"""
import collections
import sys
import threading
import time
import urllib.error
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://192.168.49.2").rstrip("/")
DURACION = float(sys.argv[2]) if len(sys.argv) > 2 else 30
RPS = float(sys.argv[3]) if len(sys.argv) > 3 else 4
RUTAS = ["/", "/api/catalog/productos/?por_pagina=4", "/api/catalog/categorias/"]
conteo = collections.Counter()
lat = []
lock = threading.Lock()


def una(path):
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(BASE + path, timeout=5) as r:
            r.read()
            code = r.status
    except urllib.error.HTTPError as e:
        code = e.code
    except Exception as e:  # noqa: BLE001
        code = f"error:{e.__class__.__name__}"
    with lock:
        conteo[code] += 1
        lat.append(time.perf_counter() - t0)


def main():
    print(f"Carga: {RPS} req/s durante {DURACION:.0f}s contra {BASE}", flush=True)
    fin = time.time() + DURACION
    i = 0
    hilos = []
    while time.time() < fin:
        t = threading.Thread(target=una, args=(RUTAS[i % len(RUTAS)],))
        t.start(); hilos.append(t); i += 1
        time.sleep(1 / RPS)
    for t in hilos:
        t.join()
    total = sum(conteo.values())
    ok = conteo.get(200, 0)
    lat.sort()
    p95 = lat[int(len(lat) * 0.95) - 1] * 1000 if lat else 0
    print(f"Resultado: {total} peticiones | 200 OK: {ok} | fallos: {total - ok} | "
          f"códigos: {dict(conteo)} | p95: {p95:.0f} ms", flush=True)
    return 0 if ok == total else 1


if __name__ == "__main__":
    sys.exit(main())
