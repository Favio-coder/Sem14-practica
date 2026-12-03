# syntax=docker/dockerfile:1
# ---------- Etapa 1: build del frontend (Vite) ----------
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

# ---------- Etapa 2: nginx sin root (uid 101) sirviendo solo estáticos ----------
FROM nginxinc/nginx-unprivileged:1.28-alpine AS runtime
LABEL org.opencontainers.image.title="tienda-web" org.opencontainers.image.version="1.0.1"
ENV AUTH_UPSTREAM=http://auth-service:8000 \
    CATALOG_UPSTREAM=http://catalog-service:8000 \
    NGINX_RESOLVER=127.0.0.11 \
    NGINX_ENVSUBST_FILTER="^(AUTH_UPSTREAM|CATALOG_UPSTREAM|NGINX_RESOLVER)$"
COPY nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY nginx/seguridad.conf /etc/nginx/snippets/seguridad.conf
COPY --from=build /app/dist /usr/share/nginx/html
USER 101
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s CMD wget -q -O /dev/null http://127.0.0.1:8080/healthz || exit 1
