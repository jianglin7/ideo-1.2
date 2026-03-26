import time
import threading
from collections import defaultdict
from typing import Dict


class Metrics:
    MAX_LATENCY_RECORDS = 10000  # 最多保留 10000 条延迟记录

    def __init__(self):
        self.llm_calls_total = 0
        self.llm_calls_success = 0
        self.llm_calls_failed = 0
        self.llm_latencies = []
        self.error_counts: Dict[str, int] = defaultdict(int)
        self._lock = threading.Lock()

    def record_llm_call(self, success: bool, latency: float, error_type: str = ""):
        with self._lock:
            self.llm_calls_total += 1
            if success:
                self.llm_calls_success += 1
                self.llm_latencies.append(latency)
                # 限制列表大小，防止内存无限增长
                if len(self.llm_latencies) > self.MAX_LATENCY_RECORDS:
                    self.llm_latencies.pop(0)
            else:
                self.llm_calls_failed += 1
                if error_type:
                    self.error_counts[error_type] += 1

    def get_stats(self) -> dict:
        with self._lock:
            if not self.llm_latencies:
                p99 = p50 = avg = 0.0
            else:
                sorted_lat = sorted(self.llm_latencies)
                p50 = sorted_lat[len(sorted_lat) // 2]
                p99 = sorted_lat[int(len(sorted_lat) * 0.99)]
                avg = sum(self.llm_latencies) / len(self.llm_latencies)

            success_rate = (self.llm_calls_success / self.llm_calls_total * 100) if self.llm_calls_total > 0 else 0.0

            return {
                "llm_calls_total": self.llm_calls_total,
                "llm_calls_success": self.llm_calls_success,
                "llm_calls_failed": self.llm_calls_failed,
                "success_rate": round(success_rate, 2),
                "latency_avg_ms": round(avg * 1000, 2),
                "latency_p50_ms": round(p50 * 1000, 2),
                "latency_p99_ms": round(p99 * 1000, 2),
                "error_counts": dict(self.error_counts)
            }


metrics = Metrics()
