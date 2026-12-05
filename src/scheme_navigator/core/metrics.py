"""Thread-safe, PII-free operational metrics registry for production readiness."""

from __future__ import annotations

import threading
import time
from collections import defaultdict
from typing import Any


class MetricsRegistry:
    """In-process telemetry counters and latencies without citizen PII."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._started_at = time.monotonic()
        self.http_requests_total = 0
        self.http_5xx_total = 0
        self.http_4xx_total = 0
        self.status_counts: dict[int, int] = defaultdict(int)
        self.latency_ms_sum = 0.0

    def record_http_response(self, status_code: int, duration_ms: float) -> None:
        with self._lock:
            self.http_requests_total += 1
            self.status_counts[int(status_code)] += 1
            self.latency_ms_sum += max(0.0, float(duration_ms))
            if 500 <= status_code < 600:
                self.http_5xx_total += 1
            elif 400 <= status_code < 500:
                self.http_4xx_total += 1

    def snapshot(self, schemes_loaded: int = 0) -> dict[str, Any]:
        with self._lock:
            avg_ms = (self.latency_ms_sum / self.http_requests_total) if self.http_requests_total else 0.0
            return {
                "uptime_seconds": round(time.monotonic() - self._started_at, 2),
                "schemes_loaded": int(schemes_loaded),
                "http_requests_total": self.http_requests_total,
                "http_4xx_total": self.http_4xx_total,
                "http_5xx_total": self.http_5xx_total,
                "avg_latency_ms": round(avg_ms, 2),
                "status_counts": {str(k): v for k, v in sorted(self.status_counts.items())},
            }


metrics_registry = MetricsRegistry()
