import json
import os
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone

from equity_tool.config import METRICS_FILE

_write_lock = threading.Lock()


class ProcessingMetrics:
    def __init__(self, metrics_file=METRICS_FILE):
        self.metrics_file = metrics_file
        self.started_at = time.perf_counter()
        self.values = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "status": "running",
        }

    def add(self, name, value):
        self.values[name] = value

    @contextmanager
    def measure(self, name):
        started_at = time.perf_counter()
        try:
            yield
        finally:
            self.values[name] = round(time.perf_counter() - started_at, 4)

    def finish(self, status="success", **details):
        self.values["status"] = status
        self.values["total_seconds"] = round(
            time.perf_counter() - self.started_at, 4
        )
        self.values.update(details)

        directory = os.path.dirname(self.metrics_file)
        if directory:
            os.makedirs(directory, exist_ok=True)

        with _write_lock:
            with open(self.metrics_file, "a", encoding="utf-8") as metrics_file:
                metrics_file.write(json.dumps(self.values) + "\n")

