import logging
import re
import time
import uuid

from prometheus_client import Counter, Histogram

from .logging import request_id_var

logger = logging.getLogger("http")

_VALID_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")

HTTP_REQUESTS = Counter(
    "http_requests_total", "Peticiones HTTP atendidas", ["method", "route", "status"]
)
HTTP_LATENCY = Histogram(
    "http_request_duration_seconds", "Latencia de peticiones HTTP", ["method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
)

_QUIET_PATHS = {"/health/live/", "/health/ready/", "/metrics/"}


class RequestIDMiddleware:
    """Propaga o genera X-Request-ID, lo devuelve en la respuesta y registra un log por petición.

    Nunca registra cabeceras (Authorization), cuerpos ni query strings.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.headers.get("X-Request-ID", "")
        rid = incoming if _VALID_ID.match(incoming) else uuid.uuid4().hex
        request.request_id = rid
        token = request_id_var.set(rid)
        start = time.perf_counter()
        try:
            response = self.get_response(request)
        finally:
            elapsed = time.perf_counter() - start
        response["X-Request-ID"] = rid
        match = getattr(request, "resolver_match", None)
        route = "/" + match.route if match and match.route else "no_route"
        HTTP_REQUESTS.labels(request.method, route, str(response.status_code)).inc()
        HTTP_LATENCY.labels(request.method, route).observe(elapsed)
        if request.path not in _QUIET_PATHS:
            logger.info(
                'method=%s path=%s status=%s duration_ms=%.1f',
                request.method, request.path, response.status_code, elapsed * 1000,
            )
        request_id_var.reset(token)
        return response
