# La Alacena · Ecosistema de microservicios (Auth + Catálogo) para una tienda de abarrotes

Práctica grupal Semana 14 de Desarrollo de Aplicaciones Web (IS093A), Unidad II: Desarrollo Web Fullstack.

La Alacena es una tienda de abarrotes web en español, responsive, con portada, categorías, buscador, catálogo con imágenes, precios y stock, carrito, registro e inicio de sesión. La forman **tres componentes independientes**:

| Componente | Tecnología | Responsabilidad | Base de datos |
|---|---|---|---|
| `auth-service/` | Django 5.2 + gunicorn | Registro, login, emisión de **JWT RS256**, identidad (`/me`), JWKS | `tienda_auth` (rol `tienda_auth_app`) |
| `catalog-service/` | Django 5.2 + gunicorn | Categorías, productos, búsqueda, pedidos de demostración, validación de JWT | `tienda_catalogo` (rol `tienda_catalogo_app`) |
| `web/` | React 19 + Vite 8, servido por nginx sin root | Frontend de la tienda | — |

> **Tienda de demostración.** No existe pago real. "Confirmar pedido" registra un *pedido de demostración* y descuenta stock, pero no cobra ni envía nada. La interfaz lo indica en la cabecera, en el carrito y en la confirmación.

---

## Índice
1. [Inicio rápido](#1-inicio-rápido)
2. [Arquitectura y decisiones técnicas](#2-arquitectura-y-decisiones-técnicas)
3. [Bases de datos aisladas por servicio](#3-bases-de-datos-aisladas-por-servicio-postgresql-existente)
4. [Red hacia el PostgreSQL existente (cambio reversible)](#4-red-hacia-el-postgresql-existente-cambio-reversible)
5. [Matriz de comunicación](#5-matriz-de-comunicación)
6. [Seguridad](#6-seguridad)
7. [Docker y Docker Compose](#7-docker-y-docker-compose)
8. [Kubernetes (Minikube)](#8-kubernetes-minikube)
9. [Cómo verificar JWT, health, métricas y escalado](#9-cómo-verificar-jwt-health-métricas-y-escalado)
10. [Resultados reales de las validaciones](#10-resultados-reales-de-las-validaciones)
11. [Capturas](#11-capturas)
12. [Reflexión técnica](#12-reflexión-técnica)
13. [Limitaciones conocidas y cómo revertir los cambios](#13-limitaciones-conocidas-y-cómo-revertir-los-cambios)
14. [Estructura del repositorio](#14-estructura-del-repositorio)

---

## 1. Inicio rápido

**Requisitos:** Linux con Docker, Minikube (driver docker), Python 3, Node 22 o superior (solo para desarrollo del frontend) y el contenedor PostgreSQL existente `product_service-db-1` en ejecución.

```bash
cd /home/favio-coder/universidad/sem14

# 1) Secretos locales (.env, ignorado por Git). No sobrescribe un .env existente.
python3 scripts/generar_env.py

# 2) Bases y roles en el PostgreSQL existente (solo crea lo que falta; no toca otras bases)
bash scripts/crear_bases.sh

# 3) Red: conectar el nodo minikube a la red docker del PostgreSQL (ver sección 4)
docker network connect product_service_backend minikube

# 4) Imágenes (etiquetas explícitas) y carga en Minikube
docker build -t tienda/auth-service:1.0.0    auth-service
docker build -t tienda/catalog-service:1.0.1 catalog-service
docker build -t tienda/web:1.0.1             web
for i in auth-service:1.0.0 catalog-service:1.0.1 web:1.0.1; do minikube image load tienda/$i; done

# 5) Ingress, Secrets y manifiestos
minikube addons enable ingress
bash scripts/k8s-crear-secrets.sh
minikube kubectl -- apply -k k8s/
minikube kubectl -- -n tienda rollout status deployment/catalog-service

# 6) Abrir la tienda
xdg-open http://$(minikube ip)/      # → http://192.168.49.2/
```

| Modo | URL de la tienda | APIs |
|---|---|---|
| **Kubernetes (Minikube + Ingress)** | **http://192.168.49.2/** | `http://192.168.49.2/api/auth/…`, `http://192.168.49.2/api/catalog/…` |
| Docker Compose | http://localhost:8088/ | `http://localhost:8001` (auth), `http://localhost:8002` (catálogo) |
| Vite dev (`cd web && npm install && npm run dev`, con Compose levantado) | http://localhost:5173/ | llama a :8001/:8002 directamente (CORS limitado a este origen) |

> `kubectl` no está instalado en el sistema; se usa `minikube kubectl --` (v1.37.0). En los ejemplos, `kubectl` equivale a `minikube kubectl --`.

---

## 2. Arquitectura y decisiones técnicas

### Diagrama de componentes

```mermaid
flowchart LR
    U[Cliente externo<br/>navegador / scripts/cliente_demo.py] -->|HTTP :80| ING

    subgraph K8S[Minikube · namespace tienda]
        ING[Ingress nginx<br/>192.168.49.2]
        ING -->|/| WEBSVC[Service web:80]
        ING -->|/api/auth| AUTHSVC[Service auth-service:8000]
        ING -->|/api/catalog| CATSVC[Service catalog-service:8000]
        WEBSVC --> WEB1[web pod ×2<br/>nginx no root]
        AUTHSVC --> AUTH1[auth-service pod ×2<br/>gunicorn · uid 10001]
        CATSVC --> CAT1[catalog-service pod ×2→3<br/>gunicorn · uid 10001]
        CAT1 -->|requests + retries + timeout<br/>X-Request-ID · JWKS y /me| AUTHSVC
        AUTH1 --> PGSVC[Service postgres-externo<br/>sin selector + EndpointSlice]
        CAT1 --> PGSVC
        JOBS[Jobs de migración<br/>auth-migrate · catalog-migrate] --> PGSVC
    end

    subgraph DOCKER[Docker · red product_service_backend · internal]
        PG[(product_service-db-1<br/>PostgreSQL 17 existente)]
        PG --- DBA[(tienda_auth)]
        PG --- DBC[(tienda_catalogo)]
        PG --- DBP[(products · intacta)]
    end

    PGSVC -->|172.25.0.2:5432<br/>vía eth1 del nodo minikube| PG
```

Versión en texto:

```
 Navegador ──HTTP──► Ingress nginx (192.168.49.2)
                      ├── /            ──► web (nginx, React)            ×2
                      ├── /api/auth    ──► auth-service (Django)         ×2 ──► tienda_auth
                      └── /api/catalog ──► catalog-service (Django)  ×2→3 ──► tienda_catalogo
                                             │  requests: timeout 1s/2s, 3 reintentos con backoff,
                                             │  X-Request-ID propagado, circuit breaker
                                             └──────────► auth-service (/api/auth/jwks/, /api/auth/me/)
 Pods ──► Service postgres-externo ──EndpointSlice──► 172.25.0.2:5432 (product_service-db-1, fuera del clúster)
```

### Decisiones técnicas

| Decisión | Motivo |
|---|---|
| **Bounded contexts:** identidad (auth) frente a catálogo y pedidos (catalog) | Cada contexto tiene su propio modelo, migraciones y base. No hay código compartido: el *boilerplate* (middleware de request-id, health) está **duplicado a propósito** en cada servicio. |
| **JWT RS256** en lugar de HS256 | Solo `auth-service` tiene la clave privada. `catalog-service` valida con la **clave pública** obtenida de `/api/auth/jwks/`, así que no puede fabricar tokens. Se validan `iss`, `aud`, `exp`, `nbf`, `kid` y solo se acepta el algoritmo RS256. |
| JWKS cacheado (10 min) en catalog | Si auth-service cae, el catálogo sigue validando tokens con la clave cacheada (verificado, ver captura 11). |
| Pedido demo llama a `auth /me` | Comunicación síncrona inter-servicio real: confirma que el usuario existe y toma una copia de nombre y email. No hay FK entre bases, solo `cliente_id`. |
| **Consistencia:** transaccional dentro del catálogo y eventual entre servicios | El descuento de stock y la creación del pedido ocurren en **una transacción** con `SELECT … FOR UPDATE` (sin sobreventa). Entre servicios no hay transacciones distribuidas: el pedido guarda una copia del nombre y email del cliente, y una `Idempotency-Key` evita pedidos duplicados por reintentos. |
| Migraciones con **Jobs** de Kubernetes, no en cada réplica | Evita migraciones concurrentes cuando hay 2 o 3 réplicas. El `readinessProbe` comprueba que no queden migraciones pendientes, así que un pod no recibe tráfico antes de tiempo. |
| gunicorn con **1 proceso y 4 hilos** | Las métricas de `prometheus_client` quedan en un único registro por pod. Se escala con réplicas de Kubernetes. |
| PostgreSQL como Service sin selector + EndpointSlice | Los pods usan el DNS estable `postgres-externo.tienda.svc.cluster.local`; la IP externa queda en un solo manifiesto. |
| Búsqueda con `unaccent` | "platano" encuentra "Plátano". `unaccent` es una extensión *trusted*: la crea el dueño de la base sin superusuario. |
| Imágenes locales en WebP más un fallback SVG | La tienda no depende de imágenes remotas. Son 41 fotos de Wikimedia Commons (licencias CC/PD) recortadas a 800×600 y 2 MB en total; los créditos están en `web/public/img/CREDITOS.md`. Si una imagen falla, se muestra `fallback-producto.svg`. |

### Endpoints

**auth-service** (puerto 8000)

| Método | Ruta | Auth | Descripción |
|---|---|---|---|
| POST | `/api/auth/registro/` | — | `{nombre, email, password}` → 201 con JWT. Valida email, nombre y fortaleza de la contraseña (validadores de Django). Devuelve 409 si el email ya existe. |
| POST | `/api/auth/login/` | — | `{email, password}` → 200 `{token, token_type, expires_in, usuario}`. Devuelve 401 con credenciales inválidas y **429** tras 5 fallos por IP+email por minuto. |
| GET | `/api/auth/me/` | Bearer | Identidad del portador del token; 401 si el token falta, es inválido o expiró. |
| GET | `/api/auth/jwks/` | — | Clave pública RSA (JWKS) para validar firmas. |
| GET | `/health/`, `/api/auth/health/` | — | BD, migraciones y clave de firma; 200 o 503. |
| GET | `/health/live/` · `/health/ready/` | — | Liveness (sin dependencias) y readiness (BD + migraciones). |
| GET | `/metrics/` | — | Métricas Prometheus (solo dentro del clúster). |

**catalog-service** (puerto 8000)

| Método | Ruta | Auth | Descripción |
|---|---|---|---|
| GET | `/api/catalog/categorias/` | — | Categorías con número de productos. |
| GET | `/api/catalog/productos/` | — | `q`, `categoria`, `orden` (`relevancia`, `precio_asc`, `precio_desc`, `nombre`), `destacado`, `ofertas`, `pagina`, `por_pagina` (máximo 48). Parámetros validados; 400 o 404 con JSON claro. |
| GET | `/api/catalog/productos/<slug>/` | — | Detalle de un producto. |
| GET | `/api/catalog/pedidos/` | **Bearer (401 sin token)** | Pedidos de demostración del cliente. |
| POST | `/api/catalog/pedidos/` | **Bearer** | `{items:[{producto_id, cantidad}]}` + `Idempotency-Key`. Devuelve 201, 409 sin stock, 401 o **503** si auth no responde. |
| GET | `/health/`, `/api/catalog/health/` | — | BD, migraciones y dependencia auth-service: `healthy` 200, `degraded` 200 (auth caído) o `unhealthy` 503 (BD caída). |
| GET | `/health/live/` · `/health/ready/` | — | Liveness, y readiness (BD + migraciones + clave JWT disponible). |
| GET | `/metrics/` | — | `http_requests_total`, `http_request_duration_seconds`, `catalog_auth_client_requests_total`, `catalog_auth_client_retries_total`, `catalog_pedidos_total`, `http_rate_limited_total`… |

Todos los errores son JSON con esta forma: `{"error": {"codigo": "...", "mensaje": "...", ...}}`.

---

## 3. Bases de datos aisladas por servicio (PostgreSQL existente)

Se usa el **PostgreSQL existente**. En el enunciado se le llama `prod`; en este equipo **no existe un contenedor con ese nombre exacto**. El único PostgreSQL activo y saludable es `product_service-db-1` (postgres:17), creado por el proyecto Compose `product_service` desde esta misma carpeta, así que se asumió que "prod" se refiere a él. **No se detuvo, reinició, recreó ni reconfiguró**, y sus volúmenes y la base `products` no se tocaron.

Lo que se creó dentro de él con [scripts/crear_bases.sh](scripts/crear_bases.sh), que es idempotente y solo crea lo que no existe:

| Objeto | Dueño | Notas |
|---|---|---|
| Rol `tienda_auth_app` (LOGIN) | — | Contraseña aleatoria en `.env` (no versionado). |
| Rol `tienda_catalogo_app` (LOGIN) | — | Contraseña aleatoria distinta. |
| Base `tienda_auth` | `tienda_auth_app` | `REVOKE CONNECT … FROM PUBLIC`: solo su dueño puede conectarse. |
| Base `tienda_catalogo` | `tienda_catalogo_app` | Igual. Extensión `unaccent` creada por su migración. |

Verificado (captura 15):
- `catalog_puede_conectar` es `f` sobre `tienda_auth`, y `auth_puede_conectar` es `f` sobre `tienda_catalogo`.
- Desde un pod de catálogo, intentar abrir `tienda_auth` falla con *"User does not have CONNECT privilege"*.
- `pg_stat_activity` muestra solo `tienda_auth_app` en `tienda_auth` y `tienda_catalogo_app` en `tienda_catalogo`, desde 172.25.0.4 (el nodo Minikube).

Cada servicio tiene **sus propias migraciones**: `auth-service/cuentas/migrations/0001_initial.py` (modelo `Usuario` con email como login) y `catalog-service/catalogo/migrations/0001_initial.py` (`Categoria`, `Producto`, `Pedido`, `PedidoItem` y `unaccent`). Los datos de demostración (7 categorías y 40 productos) se cargan con `python manage.py seed_catalogo`, que también es idempotente.

---

## 4. Red hacia el PostgreSQL existente (cambio reversible)

**Estado original** (guardado en `capturas/logs/01_preflight_entorno_inicio.txt`):
- `product_service-db-1` solo está en la red docker `product_service_backend` (172.25.0.0/16, **`internal=true`**), con IP 172.25.0.2, y **no publica puertos** al host.
- El contenedor `minikube` solo estaba en la red `minikube` (192.168.49.2), sin ruta a 172.25.0.0/16.

**Cambio mínimo aplicado** (sobre el contenedor *minikube*, **no** sobre el PostgreSQL):

```bash
docker network connect product_service_backend minikube   # minikube obtiene eth1 = 172.25.0.4
```

Comprobado: el nodo alcanza `172.25.0.2:5432` (`TCP_OK_NODE`), los pods también (`TCP_OK_POD`) y la IP del nodo sigue siendo 192.168.49.2. Docker Compose no necesita este cambio: sus servicios se unen a `product_service_backend` como **red externa** (Compose no la crea ni la borra).

**Cómo revertirlo:**

```bash
minikube kubectl -- delete namespace tienda            # opcional: retira la app
docker network disconnect product_service_backend minikube
```

---

## 5. Matriz de comunicación

| Origen → Destino | Método y endpoint | Headers | Timeout | Política de reintentos |
|---|---|---|---|---|
| Navegador → Ingress → web | `GET /`, `/assets/*`, `/img/*` | — | Ingress: connect 3 s, read 15 s | Ninguna (estáticos con caché) |
| Navegador → auth-service | `POST /api/auth/registro/`, `POST /api/auth/login/` | `Content-Type: application/json`, `X-Request-ID` | Frontend 8 s (AbortController) | **Sin reintentos** (no idempotente) |
| Navegador → auth-service | `GET /api/auth/me/` | `Authorization: Bearer <jwt>`, `X-Request-ID` | 8 s | 2 reintentos (400 ms, 800 ms) ante red, 502, 503 o 504 |
| Navegador → catalog-service | `GET /api/catalog/categorias/`, `/productos/…` | `X-Request-ID` | 8 s | 2 reintentos con backoff |
| Navegador → catalog-service | `GET/POST /api/catalog/pedidos/` | `Authorization: Bearer`, `X-Request-ID`, `Idempotency-Key` (POST) | 15 s (POST) | Sin reintento automático; el reintento manual es seguro gracias a `Idempotency-Key` |
| **catalog-service → auth-service** | `GET /api/auth/jwks/` (clave pública, cacheada 10 min) | `X-Request-ID` (propagado), `User-Agent: catalog-service/1.0` | **connect 1.0 s, read 2.0 s** | urllib3 `Retry`: **3 reintentos**, `backoff_factor=0.3` (0.3 → 0.6 → 1.2 s, máximo 2 s), solo `GET/HEAD`, ante errores de conexión y `502/503/504`, respetando `Retry-After`. **Circuit breaker:** 5 fallos seguidos → *fail fast* durante 15 s |
| **catalog-service → auth-service** | `GET /api/auth/me/` (al crear un pedido) | `Authorization` reenviado (nunca registrado en logs), `X-Request-ID` propagado | 1.0 s / 2.0 s | Igual que la fila anterior. Si se agotan los reintentos, responde **503 + `Retry-After: 5`** |
| catalog-service → auth-service (health) | `GET /health/live/` | `X-Request-ID` | 0.5 s / 1.0 s | Igual que arriba (en la práctica falla rápido) |
| auth/catalog → PostgreSQL | TCP 5432 vía `postgres-externo` | — | `connect_timeout=3` s; `CONN_MAX_AGE=60` + `CONN_HEALTH_CHECKS` | Ninguna; si la BD falla, readiness falla y el pod sale del Service |
| `scripts/cliente_demo.py` → Ingress | Todos los anteriores | `X-Request-ID`, `Authorization` | 8 s | Reintenta solo `GET` ante 502, 503 o 504 (3 veces, respetando `Retry-After`) |

Todo el tráfico entre servicios usa **DNS interno de Kubernetes** (`auth-service.tienda.svc.cluster.local:8000`).

---

## 6. Seguridad

- **Secretos:** `.env` (permisos 600, ignorado por Git) se genera con valores aleatorios. `.env.example` y `k8s/secrets.example.yaml` solo tienen valores ficticios. Los Secrets de Kubernetes se crean desde `.env` con `scripts/k8s-crear-secrets.sh` (por descriptores de archivo, sin argumentos visibles ni archivos temporales). **Segregados:** `auth-secret` (con la clave privada JWT) y `catalog-secret` (sin ella).
- **JWT:** RS256, TTL de 1 h, claims `iss/aud/sub/exp/nbf/iat/jti/scope` y cabecera `kid`. Las rutas protegidas devuelven **401** JSON con `WWW-Authenticate` cuando el token falta, está alterado o expiró.
- **Logs sin secretos:** nunca se registran cabeceras, cuerpos ni query strings; los emails se enmascaran (`an***@dominio`). El frontend guarda el JWT en `sessionStorage` y nunca lo imprime.
- **CORS:** solo `http://localhost:5173` (Vite dev). En producción todo va por el mismo origen (Ingress), así que no hace falta CORS.
- **Rate limiting:** login con 5 fallos por minuto por IP+email → 429 + `Retry-After`; API del catálogo con 300 solicitudes por minuto por IP → 429.
- **Contenedores:** multi-stage, usuario **no root** (10001 en Django, 101 en nginx), `readOnlyRootFilesystem`, `allowPrivilegeEscalation: false`, `capabilities: drop ALL`, `seccompProfile: RuntimeDefault` y `automountServiceAccountToken: false`.
- **nginx:** cabeceras CSP (`script-src 'self'`, sin `unsafe-eval`), `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`, `server_tokens off`.
- **NetworkPolicies:** se niega todo el tráfico entrante por defecto. Se permite: ingress-nginx → web/auth/catalog, catalog → auth y web → auth/catalog. **Verificado:** un pod `app=np-test` queda **BLOQUEADO** y un pod `app=web` sí **ALCANZA** auth-service.

---

## 7. Docker y Docker Compose

Los Dockerfiles son multi-stage:
- **Django:** `builder` crea un virtualenv; `runtime` es `python:3.12-slim` sin herramientas de build, `USER 10001` y `HEALTHCHECK`. Tamaño: 277–280 MB.
- **web:** `node:22-alpine` compila con Vite y el runtime es `nginx-unprivileged:1.28-alpine` (uid 101). Tamaño: 86 MB.

```bash
docker compose up -d --build     # auth :8001, catálogo :8002, web :8088 (solo en 127.0.0.1)
python3 scripts/cliente_demo.py http://localhost:8088
docker compose down              # NUNCA usar -v ni --remove-orphans
```

`docker-compose.yml`:
- Usa el nombre de proyecto propio **`tienda-abarrotes`**, distinto de `product_service`, por lo que no puede detener ni recrear `product_service-db-1` ni `pgadmin`.
- No define ningún PostgreSQL y se une a `product_service_backend` como red **externa**.
- Corre con `read_only`, `cap_drop: ALL` y `no-new-privileges`.
- En desarrollo migra al arrancar (una sola réplica). Cada servicio recibe **solo sus variables**.

---

## 8. Kubernetes (Minikube)

| Archivo | Contenido |
|---|---|
| `k8s/00-namespace.yaml` | Namespace `tienda` |
| `k8s/01-configmaps.yaml` | `auth-config`, `catalog-config`, `web-config` (no sensibles: hosts, timeouts, reintentos, CORS…) |
| `k8s/secrets.example.yaml` | Forma de los Secrets con valores ficticios (**no se aplica**) |
| `k8s/02-postgres-externo.yaml` | Service sin selector + EndpointSlice → 172.25.0.2:5432 |
| `k8s/10-auth-service.yaml` | Deployment (2 réplicas, imagen `tienda/auth-service:1.0.0`) + Service + PDB |
| `k8s/11-catalog-service.yaml` | Deployment (2 réplicas, escalable a 3, `tienda/catalog-service:1.0.1`) + Service + PDB |
| `k8s/12-web.yaml` | Deployment (2 réplicas, `tienda/web:1.0.1`) + Service :80 + PDB |
| `k8s/20-jobs-migraciones.yaml` | Jobs `auth-migrate-1-0-0`, `catalog-migrate-1-0-1` (migrate + seed) |
| `k8s/30-ingress.yaml` | Ingress `tienda` (clase nginx): `/api/auth`, `/api/catalog`, `/` |
| `k8s/40-networkpolicies.yaml` | Políticas de red básicas |
| `k8s/kustomization.yaml` | `kubectl apply -k k8s/` |

**Sondas** (Django):
- `startupProbe`: `/health/live/` cada 2 s, hasta 30 intentos.
- `readinessProbe`: `/health/ready/` cada 5 s, timeout 3 s, umbral 3. Comprueba BD, migraciones y, en catálogo, la clave JWT.
- `livenessProbe`: `/health/live/` cada 10 s, timeout 2 s, umbral 3. Sin dependencias externas, para evitar reinicios en cascada si cae la BD.

**Recursos:**
- Django: requests 50m/96Mi, limits 500m/256Mi.
- nginx: requests 10m/16Mi, limits 200m/64Mi.

**Rollout:**
- `RollingUpdate` con `maxSurge: 1, maxUnavailable: 0`.
- `preStop: sleep 5` y `graceful_timeout` de gunicorn de 20 s.
- PDB con `minAvailable: 1`.

Nombres reales de los Deployments: **`auth-service`**, **`catalog-service`** y **`web`**, en el namespace **`tienda`**.

```bash
kubectl -n tienda scale deployment/catalog-service --replicas=3
kubectl -n tienda rollout status deployment/catalog-service
kubectl -n tienda get pods -l app=catalog-service
```

> El manifiesto declara 2 réplicas como base. `kubectl scale` es imperativo: un `kubectl apply -k k8s/` posterior vuelve a 2. Para fijar 3, cambia `replicas: 3` en `k8s/11-catalog-service.yaml`.

**Re-ejecutar migraciones** (los Jobs son inmutables): `kubectl -n tienda delete job catalog-migrate-1-0-1 && kubectl apply -k k8s/`.

---

## 9. Cómo verificar JWT, health, métricas y escalado

```bash
# Validación de extremo a extremo (registro, login, JWT, 401, pedido, 429, health)
python3 scripts/cliente_demo.py http://192.168.49.2

# JWT manual
curl -s -X POST http://192.168.49.2/api/auth/login/ -H 'Content-Type: application/json' \
     -d '{"email":"tu@correo.com","password":"…"}'
curl -i http://192.168.49.2/api/catalog/pedidos/                                   # → 401 token_ausente
curl -i -H "Authorization: Bearer $TOKEN" http://192.168.49.2/api/catalog/pedidos/ # → 200

# Health y métricas
curl -s http://192.168.49.2/api/catalog/health/ | python3 -m json.tool
kubectl -n tienda port-forward deploy/catalog-service 8002:8000 &  curl -s localhost:8002/metrics/ | grep catalog_

# Trazabilidad: enviar un X-Request-ID y buscarlo en ambos servicios
kubectl -n tienda logs -l app=catalog-service --prefix | grep <request-id>
kubectl -n tienda logs -l app=auth-service    --prefix | grep <request-id>

# Carga ligera (rollouts y escalado sin errores)
python3 scripts/prueba_carga.py http://192.168.49.2 30 5

# Resiliencia: apaga auth-service, observa reintentos y 503, y lo restaura
python3 scripts/capturas/prueba_resiliencia.py http://192.168.49.2 prueba-$(date +%s)
```

---

## 10. Resultados reales de las validaciones

Todas se ejecutaron el 2026-12-03. La salida completa está en `capturas/logs/`.

| # | Validación | Resultado |
|---|---|---|
| 1 | Los 3 servicios levantan y sus pods están Ready | ✅ `auth-service 2/2`, `catalog-service 2/2`, `web 2/2`, Jobs `Complete` (captura 06) |
| 2 | La tienda se abre vía Ingress | ✅ `http://192.168.49.2/` → 200; navegador sin errores JS (capturas 03, 07) |
| 3 | El catálogo muestra imágenes, precios, categorías y stock | ✅ 7 categorías y 40 productos con foto local (captura 04) |
| 4 | Registro y login emiten JWT | ✅ 201/200, JWT RS256 con `kid=tienda-key-1`, `exp` 3600 s (captura 05) |
| 5 | Catálogo con JWT válido | ✅ `GET /api/catalog/pedidos/` → 200; `POST` → 201 |
| 6 | Ruta protegida sin token o con token alterado | ✅ **401** (`token_ausente` / `token_invalido`) |
| 7 | catalog → auth con timeout, reintentos y X-Request-ID | ✅ El mismo `X-Request-ID` aparece en los logs de ambos servicios (captura 10). Con auth caído: 1 intento + **3 reintentos con backoff**, `ConnectTimeout` de 1 s, **503 en 5.8 s** con `Retry-After: 5`; el catálogo público sigue en 200 (`degraded`) y, al volver auth, el pedido da 201 (captura 11) |
| 8 | Health y métricas | ✅ `/health/` healthy en ambos; `/metrics/` expone contadores HTTP, de login, de pedidos y del cliente inter-servicio (captura 08) |
| 9 | `kubectl scale deployment/catalog-service --replicas=3` | ✅ **3/3 Ready**, 3 endpoints en el Service, 60/60 peticiones OK durante la prueba (captura 09) |
| 10 | Probes funcionales | ✅ startup, readiness y liveness configuradas y pasando; readiness detecta BD y migraciones (captura 08) |
| 11 | Pods usan `tienda_auth` / `tienda_catalogo` del PostgreSQL existente | ✅ `pg_stat_activity` desde 172.25.0.4; `products` y `postgres` intactas; aislamiento CONNECT verificado (captura 15) |
| + | Rolling update 1.0.0 → 1.0.1 bajo carga | ✅ **374/374 peticiones 200, 0 fallos**, p95 9 ms (captura 12) |
| + | Rate limit | ✅ 429 + `Retry-After: 60` (en K8s tras 11 intentos: el contador es por pod y hay 2 réplicas) |
| + | Docker Compose | ✅ 11/11 validaciones en `http://localhost:8088`; contenedores no root, solo lectura, `cap_drop ALL` (captura 16) |
| + | NetworkPolicy | ✅ pod no autorizado BLOQUEADO; pod `app=web` permitido (captura 15) |

---

## 11. Capturas

Todas son **reales**:
- **Navegador:** capturas de Chromium headless (Playwright) contra la tienda desplegada.
- **Terminal:** comandos ejecutados de verdad por [scripts/capturas/terminal_a_png.py](scripts/capturas/terminal_a_png.py). Guarda la salida literal en `capturas/logs/*.txt` y la renderiza a PNG con estilo de terminal; no es una captura de un emulador de terminal. Los JWT y posibles contraseñas se enmascaran automáticamente.

| Archivo | Qué demuestra |
|---|---|
| `01_preflight_entorno.png` | Estado inicial de Docker, Minikube, redes y bases, registrado **antes** de cualquier cambio (log original: `logs/01_preflight_entorno_inicio.txt`) |
| `02_estructura_proyecto.png` | Estructura final de carpetas del repositorio |
| `03_tienda_inicio.png` | Portada: hero, buscador, categorías, destacados y ofertas |
| `04_tienda_catalogo.png` | Catálogo con filtros por categoría, imágenes, precios, descuentos y stock |
| `05_login_y_jwt.png` | Registro y sesión iniciada en la UI, y respuesta real del login con el **token enmascarado** y sus claims |
| `06_servicios_kubernetes.png` | Deployments, pods, Services, EndpointSlices, Jobs, PDB y NetworkPolicies |
| `07_ingress_tienda.png` | Ingress con sus reglas y la tienda abierta en `http://192.168.49.2/` |
| `08_health_metrics.png` | `/health/`, `/health/ready/`, configuración de las probes y métricas Prometheus |
| `09_escala_catalogo.png` | `kubectl scale … --replicas=3` → 3/3 Ready y carga sin errores |
| `10_logs_request_id.png` | El mismo `X-Request-ID` en los logs de catalog-service y auth-service |
| `11_resiliencia_reintentos_503.png` | Extra: auth caído → reintentos con backoff, 503 + Retry-After; recuperación |
| `12_rollout_sin_downtime.png` | Extra: rolling update 1.0.0 → 1.0.1 con 0 errores bajo carga |
| `13_tienda_movil.png` | Extra: diseño responsive en móvil (390×844) |
| `14_carrito_pedido_demo.png` | Extra: carrito con cantidades y subtotal, y pedido de demostración confirmado (stock descontado) |
| `15_aislamiento_bd_y_red.png` | Extra: database-per-service, privilegios CONNECT, conexiones activas y NetworkPolicies |
| `16_docker_compose.png` | Extra: Docker Compose operativo (11/11) y hardening de los contenedores |

Se regeneran con `scripts/capturas/capturas_web.py` (navegador) y `scripts/capturas/terminal_a_png.py` (terminal). Requieren Playwright y Pillow en un virtualenv.

---

## 12. Reflexión técnica

### ¿Cuándo conviene un monolito frente a microservicios?

Un **monolito modular** conviene cuando:
- El equipo es pequeño, como en este laboratorio de 1 o 2 personas.
- El dominio todavía cambia mucho.
- Se necesitan transacciones fuertes entre entidades.
- La carga es homogénea.

Un solo despliegue, una sola base y llamadas en memoria evitan la latencia de red, los fallos parciales, la consistencia eventual y el costo operativo (CI/CD por servicio, observabilidad distribuida, gestión de secretos, versionado de APIs).

**Los microservicios se justifican** cuando:
- Hay *bounded contexts* claros con equipos y ritmos de despliegue distintos.
- Algunas partes necesitan escalar de forma diferente. Aquí, el catálogo, de lectura intensiva, escala a 3 réplicas mientras auth sigue en 2.
- Hay requisitos de aislamiento de fallos o seguridad. Aquí, solo auth tiene la clave privada y la base de usuarios.

Este proyecto muestra **ambas caras**:
- La ganancia: un fallo de auth no tumba el catálogo público (captura 11), y se despliega una nueva versión del catálogo sin tocar auth (captura 12).
- El costo: hizo falta un cliente con timeouts, reintentos y circuit breaker, propagar `X-Request-ID`, un Job de migración por servicio, Secrets segregados y aceptar que el nombre del cliente en un pedido es una copia, no un JOIN.

Para una tienda real pequeña, la recomendación sería empezar con un monolito modular y extraer servicios cuando el dominio o la escala lo pidan.

### ¿Qué puede fallar primero si se omite readinessProbe?

Sin `readinessProbe`, Kubernetes marca el pod como listo en cuanto el contenedor arranca y **lo agrega de inmediato a los endpoints del Service**. Lo primero que falla es **el tráfico que llega a pods que aún no pueden atenderlo**:

1. **Durante un rollout o un escalado:** las peticiones llegan a un gunicorn que todavía carga Django, o a un pod cuya BD o migraciones no están listas, y aparecen errores 502/503 y *connection refused* en el Ingress. Con readiness, la prueba de rollout dio 374/374 OK. Sin ella, el `maxUnavailable: 0` pierde sentido, porque el pod "nuevo" cuenta como disponible antes de tiempo y Kubernetes **termina los pods viejos demasiado pronto**.
2. **Cuando una dependencia falla en caliente** (por ejemplo, se pierde la BD externa): el pod sigue recibiendo tráfico y devolviendo errores en lugar de salir del balanceo.
3. En catálogo, un pod sin la clave pública JWT (auth inaccesible al arrancar) aceptaría tráfico y respondería 503 a toda ruta con token.

El error opuesto también es importante. Poner dependencias externas en la **livenessProbe** provocaría reinicios en cascada cuando cae la BD. Por eso aquí liveness solo comprueba el proceso y readiness comprueba las dependencias.

### ¿Cómo se puede hacer un rollout sin downtime?

Lo que se aplicó y se midió en la captura 12, con 0 errores en 374 peticiones:

1. **`RollingUpdate` con `maxSurge: 1` y `maxUnavailable: 0`:** siempre se crea un pod nuevo antes de quitar uno viejo, y la capacidad nunca baja de las réplicas deseadas.
2. **`readinessProbe` real** (BD + migraciones + dependencias): el pod nuevo solo entra al Service cuando puede atender.
3. **Apagado ordenado:** `preStop: sleep 5` da tiempo a que el Endpoint del pod se retire de kube-proxy y del Ingress antes del SIGTERM. Después, gunicorn termina las peticiones en curso (`graceful_timeout` de 20 s) dentro de `terminationGracePeriodSeconds: 30`.
4. **Migraciones compatibles hacia atrás**, ejecutadas en un Job **antes** del cambio de imagen (patrón *expand/contract*). Durante el rollout conviven la versión vieja y la nueva sobre el mismo esquema.
5. **PodDisruptionBudget** (`minAvailable: 1`), para que *drains* o mantenimientos no dejen el servicio sin réplicas.
6. **Imágenes con versión explícita** (`1.0.0` → `1.0.1`, nunca `latest`), lo que permite `kubectl rollout undo deployment/catalog-service` si algo falla.
7. Opcionalmente, varias réplicas en nodos distintos (anti-affinity) y estrategias *blue/green* o *canary* con el Ingress.

---

## 13. Limitaciones conocidas y cómo revertir los cambios

**Limitaciones**
- **Nombre del contenedor:** el enunciado dice `prod`, pero el contenedor real es `product_service-db-1` (ver sección 3).
- **IP externa fija:** el EndpointSlice apunta a `172.25.0.2`. Si `product_service-db-1` se recrea con otra IP, hay que actualizar `k8s/02-postgres-externo.yaml`. Si Minikube se recrea (`minikube delete`), hay que repetir `docker network connect`.
- **CONNECT por defecto en bases existentes:** los roles nuevos heredan el privilegio `CONNECT` que PostgreSQL da a `PUBLIC` sobre `postgres` y `products`, aunque sin permisos sobre sus tablas. No se revocó porque modificaría bases existentes. Si se desea: `REVOKE CONNECT ON DATABASE products FROM PUBLIC;`, verificando antes que las aplicaciones de `products` no dependan de ese privilegio.
- **Rate limiting y circuit breaker por pod** (memoria local): con N réplicas, el límite efectivo es aproximadamente N veces mayor. Para límites globales haría falta Redis o el rate limiting del Ingress.
- **Sin HTTPS:** el Ingress sirve HTTP en la red local de Minikube. En producción: TLS en el Ingress (cert-manager), cookies `HttpOnly` en lugar de `sessionStorage` y *refresh tokens*.
- **`TRUST_X_FORWARDED_FOR`:** se confía en la cabecera que fija ingress-nginx. Si se entra por el proxy nginx de la web, un cliente podría falsificarla.
- **Sin HPA:** el addon `metrics-server` está deshabilitado. El escalado se demostró con `kubectl scale`. Las métricas se exponen en formato Prometheus, pero no se instaló un Prometheus que las recoja.
- **Pedidos de demostración:** no hay pagos, envíos ni panel de administración. El stock se puede restablecer con `kubectl -n tienda exec deploy/catalog-service -- python manage.py seed_catalogo --reset-stock`.
- **Imágenes:** fotos genéricas de Wikimedia Commons (no son los productos exactos); créditos y licencias en `web/public/img/CREDITOS.md`.

**Cómo revertir todo lo realizado** (comandos documentados; **no** se ejecutaron)

```bash
# 1. Aplicación en Kubernetes
minikube kubectl -- delete namespace tienda
# 2. Addon de Ingress (estaba deshabilitado antes)
minikube addons disable ingress
# 3. Cambio de red reversible
docker network disconnect product_service_backend minikube
# 4. Stack de Compose (solo este proyecto)
docker compose down
# 5. Imágenes locales
docker rmi tienda/auth-service:1.0.0 tienda/catalog-service:1.0.0 tienda/catalog-service:1.0.1 tienda/web:1.0.0 tienda/web:1.0.1
# 6. (Opcional, destruye los datos de la tienda) bases y roles creados en el PostgreSQL existente
docker exec -i product_service-db-1 psql -U <superusuario> -d postgres <<'SQL'
DROP DATABASE IF EXISTS tienda_auth;
DROP DATABASE IF EXISTS tienda_catalogo;
DROP ROLE IF EXISTS tienda_auth_app;
DROP ROLE IF EXISTS tienda_catalogo_app;
SQL
```

---

## 14. Estructura del repositorio

```
sem14/
├── auth-service/          Django: cuentas (Usuario), JWT RS256, health, métricas, Dockerfile
│   ├── config/            settings (todo por variables de entorno), urls, wsgi
│   ├── core/              request-id + logs + métricas, health checks
│   └── cuentas/           modelo, tokens.py, views.py, migrations/
├── catalog-service/       Django: catálogo, pedidos demo, validación JWT, cliente inter-servicio
│   ├── catalogo/          modelos, views, auth.py (JWT/JWKS), seed_catalogo, data/semilla.json, migrations/
│   ├── core/              request-id + logs + métricas + rate limit, health checks
│   └── utils/client.py    requests + Retry/backoff + timeout + X-Request-ID + circuit breaker
├── web/                   React + Vite, nginx sin root, imágenes locales WebP + fallback
├── k8s/                   Namespace, ConfigMaps, Secret de ejemplo, Deployments, Services, PDB,
│                          Jobs de migración, Ingress, NetworkPolicies, kustomization
├── scripts/               generar_env.py, crear_bases.sh, k8s-crear-secrets.sh, cliente_demo.py,
│                          prueba_carga.py, imagenes/ (descarga y créditos), capturas/
├── capturas/              PNG de evidencias + logs/ con la salida real en texto
├── docker-compose.yml     Desarrollo local (usa el PostgreSQL existente por red externa)
├── .env.example           Variables con valores ficticios
└── .gitignore             Excluye .env, claves, node_modules, dist…
```

**Roles técnicos** (según la guía) y dónde se reflejan:
- **Arquitecto de Microservicios y BD:** secciones 2 y 3, y las migraciones de cada servicio.
- **Ingeniero de Contenedores y K8s:** Dockerfiles, `docker-compose.yml` y `k8s/`.
- **Especialista en Comunicación y Seguridad:** `utils/client.py`, `catalogo/auth.py`, `cuentas/tokens.py` y secciones 5 y 6.
- **QA de Observabilidad y Escalado:** health, probes, métricas, `prueba_carga.py`, `prueba_resiliencia.py` y secciones 9 y 10.
