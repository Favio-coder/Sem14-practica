# syntax=docker/dockerfile:1
# ---------- Etapa 1: construir dependencias en un virtualenv ----------
FROM python:3.12-slim AS builder
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
COPY requirements.txt .
RUN python -m venv /opt/venv \
 && /opt/venv/bin/pip install --upgrade pip \
 && /opt/venv/bin/pip install -r requirements.txt \
 && find /opt/venv -name '__pycache__' -prune -exec rm -rf {} +

# ---------- Etapa 2: runtime mínimo, sin herramientas de build, usuario no root ----------
FROM python:3.12-slim AS runtime
LABEL org.opencontainers.image.title="catalog-service" org.opencontainers.image.version="1.0.1"
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=config.settings
RUN groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app
WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
# El código queda como root (solo lectura para el usuario de la app)
COPY . .
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health/live/', timeout=2).status==200 else 1)"
CMD ["gunicorn", "-c", "gunicorn.conf.py", "config.wsgi:application"]
