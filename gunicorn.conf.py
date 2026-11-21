"""Gunicorn settings for production. Gunicorn reads this file automatically.

One worker keeps memory near 0.5 GB: the router's embedding model and PyTorch take
about 400 MB per process. Threads let that worker serve several requests at once.
"""

import os

bind = f"0.0.0.0:{os.environ.get('PORT', '8000')}"
workers = int(os.environ.get("WEB_CONCURRENCY", "1"))
threads = int(os.environ.get("GUNICORN_THREADS", "4"))
# The router may try up to three models, each with ROUTER_TIMEOUT_SECONDS (120 s by default).
timeout = int(os.environ.get("GUNICORN_TIMEOUT", "400"))
accesslog = "-"


def post_worker_init(worker):
    """Load the embedding model now, so the first user doesn't wait about 15 seconds."""
    from router import classifier

    classifier.predict("warm up")
