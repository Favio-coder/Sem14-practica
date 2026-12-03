"""Cliente HTTP hacia auth-service.

- requests.Session con urllib3 Retry: reintentos LIMITADOS con backoff exponencial
  (0.3s, 0.6s, 1.2s...) solo para errores de conexión y 502/503/504, y solo en métodos idempotentes.
- Timeout explícito (conexión, lectura) en cada llamada: nunca se espera indefinidamente.
- Propaga X-Request-ID de la petición entrante para trazar la llamada en los logs de ambos servicios.
- Circuit breaker simple: tras N fallos consecutivos responde rápido (fail fast) durante unos segundos.
"""
import logging
import threading
import time

import requests
from django.conf import settings
from prometheus_client import Counter, Histogram
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from core.logging import request_id_var

logger = logging.getLogger("auth_client")

AUTH_CALLS = Counter("catalog_auth_client_requests_total", "Llamadas a auth-service",
                     ["endpoint", "outcome"])
AUTH_RETRIES = Counter("catalog_auth_client_retries_total", "Reintentos hacia auth-service", ["endpoint"])
AUTH_LATENCY = Histogram("catalog_auth_client_duration_seconds", "Latencia de llamadas a auth-service",
                         ["endpoint"], buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10))


class AuthServiceUnavailable(Exception):
    """auth-service no respondió a tiempo tras los reintentos o el circuito está abierto."""


class _CircuitBreaker:
    def __init__(self, threshold, open_seconds):
        self.threshold, self.open_seconds = threshold, open_seconds
        self.failures, self.opened_at = 0, 0.0
        self.lock = threading.Lock()

    def allow(self):
        with self.lock:
            if self.failures < self.threshold:
                return True
            return time.monotonic() - self.opened_at >= self.open_seconds  # half-open

    def success(self):
        with self.lock:
            self.failures = 0

    def failure(self):
        with self.lock:
            self.failures += 1
            if self.failures >= self.threshold:
                self.opened_at = time.monotonic()

    @property
    def state(self):
        return "open" if self.failures >= self.threshold else "closed"


def _build_session():
    retry = Retry(
        total=settings.AUTH_MAX_RETRIES,
        connect=settings.AUTH_MAX_RETRIES,
        read=1,
        status=settings.AUTH_MAX_RETRIES,
        backoff_factor=settings.AUTH_BACKOFF_FACTOR,
        backoff_max=2.0,
        status_forcelist=(502, 503, 504),
        allowed_methods=frozenset({"GET", "HEAD"}),
        respect_retry_after_header=True,
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry, pool_connections=4, pool_maxsize=8)
    s = requests.Session()
    s.mount("http://", adapter)
    s.mount("https://", adapter)
    s.headers.update({"User-Agent": "catalog-service/1.0", "Accept": "application/json"})
    return s


_session = None
_session_lock = threading.Lock()
breaker = None


def _get_session():
    global _session, breaker
    with _session_lock:
        if _session is None:
            _session = _build_session()
            breaker = _CircuitBreaker(settings.AUTH_CIRCUIT_FAILURES, settings.AUTH_CIRCUIT_OPEN_SECONDS)
    return _session


def call_auth_service(endpoint: str, authorization: str | None = None,
                      timeout: tuple[float, float] | None = None) -> requests.Response:
    """GET a auth-service. Devuelve la respuesta (cualquier status) o lanza AuthServiceUnavailable."""
    session = _get_session()
    if not breaker.allow():
        AUTH_CALLS.labels(endpoint, "circuit_open").inc()
        logger.warning("circuito abierto hacia auth-service endpoint=%s: fail fast", endpoint)
        raise AuthServiceUnavailable("circuito abierto")

    headers = {"X-Request-ID": request_id_var.get() if request_id_var.get() != "-" else ""}
    if not headers["X-Request-ID"]:
        headers.pop("X-Request-ID")
    if authorization:
        headers["Authorization"] = authorization  # se reenvía, jamás se registra en logs
    url = settings.AUTH_SERVICE_URL + endpoint
    timeout = timeout or (settings.AUTH_CONNECT_TIMEOUT, settings.AUTH_READ_TIMEOUT)
    start = time.perf_counter()
    try:
        resp = session.get(url, headers=headers, timeout=timeout)
    except requests.RequestException as exc:
        elapsed = time.perf_counter() - start
        breaker.failure()
        AUTH_CALLS.labels(endpoint, "error").inc()
        AUTH_LATENCY.labels(endpoint).observe(elapsed)
        logger.error("llamada a auth-service FALLÓ endpoint=%s error=%s duration_ms=%.0f circuito=%s",
                     endpoint, exc.__class__.__name__, elapsed * 1000, breaker.state)
        raise AuthServiceUnavailable(exc.__class__.__name__) from exc

    elapsed = time.perf_counter() - start
    retries = len(resp.raw.retries.history) if getattr(resp.raw, "retries", None) else 0
    if retries:
        AUTH_RETRIES.labels(endpoint).inc(retries)
    AUTH_LATENCY.labels(endpoint).observe(elapsed)
    if resp.status_code >= 500:
        breaker.failure()
        AUTH_CALLS.labels(endpoint, "5xx").inc()
    else:
        breaker.success()
        AUTH_CALLS.labels(endpoint, str(resp.status_code)).inc()
    logger.info("llamada a auth-service endpoint=%s status=%s intentos=%s duration_ms=%.0f",
                endpoint, resp.status_code, retries + 1, elapsed * 1000)
    if resp.status_code >= 500:
        raise AuthServiceUnavailable(f"HTTP {resp.status_code}")
    return resp
