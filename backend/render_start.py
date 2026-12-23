"""Run the demo API and its Celery worker in one Render free web service.

Render's free services do not provide shared persistent disks. Co-locating the
processes lets the demo worker read the files uploaded by the API while the
service is awake. This is intended for a temporary demo, not production scale.
"""

from __future__ import annotations

import logging
import os
import signal
import subprocess
import sys
import threading
import time


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("dataforge.render")
shutdown_requested = threading.Event()
children: list[subprocess.Popen[bytes]] = []


def _request_shutdown(signum: int, _frame: object) -> None:
    if shutdown_requested.is_set():
        return
    logger.info("Received signal %s; stopping API and Celery worker", signum)
    shutdown_requested.set()
    for child in children:
        if child.poll() is None:
            child.terminate()


def _stop_children() -> None:
    for child in children:
        if child.poll() is None:
            child.terminate()
    for child in children:
        if child.poll() is None:
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


def main() -> int:
    port = os.environ.get("PORT", "10000")
    subprocess.run(["alembic", "upgrade", "head"], check=True)

    signal.signal(signal.SIGTERM, _request_shutdown)
    signal.signal(signal.SIGINT, _request_shutdown)

    worker = subprocess.Popen(
        [
            "celery",
            "-A",
            "app.core.celery_app:celery_app",
            "worker",
            "--loglevel=INFO",
            "--concurrency=1",
            "--pool=solo",
            "--without-gossip",
            "--without-mingle",
        ]
    )
    api = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "0.0.0.0",
            "--port",
            port,
        ]
    )
    children.extend((worker, api))

    try:
        while not shutdown_requested.wait(timeout=0.5):
            for name, process in (("Celery worker", worker), ("API", api)):
                exit_code = process.poll()
                if exit_code is not None:
                    logger.error("%s exited unexpectedly with code %s", name, exit_code)
                    _request_shutdown(signal.SIGTERM, None)
                    return exit_code or 1
    finally:
        _stop_children()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
