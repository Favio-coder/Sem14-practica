# Un proceso con hilos: las métricas de prometheus_client quedan en un solo registro
# y el escalado se hace con réplicas de Kubernetes, no con workers.
import os

bind = "0.0.0.0:8000"
workers = int(os.getenv("GUNICORN_WORKERS", "1"))
worker_class = "gthread"
threads = int(os.getenv("GUNICORN_THREADS", "4"))
timeout = 30
graceful_timeout = 20          # SIGTERM -> termina peticiones en curso
keepalive = 5
worker_tmp_dir = "/dev/shm"     # compatible con readOnlyRootFilesystem
accesslog = None                # el middleware escribe un log por petición con request_id
errorlog = "-"
loglevel = os.getenv("GUNICORN_LOGLEVEL", "info")
