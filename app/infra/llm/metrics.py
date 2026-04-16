import time
import threading
from collections import defaultdict, deque
from typing import Any, Callable, Dict
from functools import wraps
import asyncio
from app.core.config import settings


class Metrics:
    def __init__(self, max_latency_records: int):
        self.max_latency_records = max_latency_records
        # LLM 调用统计
        self.llm_calls_total = 0
        self.llm_calls_success = 0
        self.llm_calls_failed = 0
        self.llm_latencies: deque[float] = deque(maxlen=self.max_latency_records)
        self.error_counts: Dict[str, int] = defaultdict(int)

        # 服务接口统计
        self.service_calls: Dict[str, Dict[str, int]] = defaultdict(lambda: {
            "total": 0,
            "success": 0,
            "failed": 0
        })
        self.service_latencies: Dict[str, deque] = defaultdict(
            lambda: deque(maxlen=self.max_latency_records)
        )

        self._lock = threading.Lock()

    def reconfigure(self, max_latency_records: int):
        """动态更新延迟记录上限，保留最近数据。"""
        with self._lock:
            if max_latency_records <= 0 or max_latency_records == self.max_latency_records:
                return
            self.max_latency_records = max_latency_records
            self.llm_latencies = deque(self.llm_latencies, maxlen=self.max_latency_records)
            self.service_latencies = defaultdict(
                lambda: deque(maxlen=self.max_latency_records),
                {
                    name: deque(latencies, maxlen=self.max_latency_records)
                    for name, latencies in self.service_latencies.items()
                },
            )

    def record_llm_call(self, success: bool, latency: float, error_type: str = ""):
        with self._lock:
            self.llm_calls_total += 1
            if success:
                self.llm_calls_success += 1
                self.llm_latencies.append(latency)
            else:
                self.llm_calls_failed += 1
                if error_type:
                    self.error_counts[error_type] += 1

    def record_service_call(self, service_name: str, success: bool, latency: float):
        """记录服务接口调用"""
        with self._lock:
            self.service_calls[service_name]["total"] += 1
            if success:
                self.service_calls[service_name]["success"] += 1
                self.service_latencies[service_name].append(latency)
            else:
                self.service_calls[service_name]["failed"] += 1

    def get_stats(self) -> dict:
        with self._lock:
            # LLM 统计
            if not self.llm_latencies:
                p99 = p50 = avg = 0.0
            else:
                sorted_lat = sorted(self.llm_latencies)
                p50 = sorted_lat[len(sorted_lat) // 2]
                p99 = sorted_lat[int(len(sorted_lat) * 0.99)]
                avg = sum(self.llm_latencies) / len(self.llm_latencies)

            success_rate = (self.llm_calls_success / self.llm_calls_total * 100) if self.llm_calls_total > 0 else 0.0

            # 服务接口统计
            services_stats = {}
            for service_name, calls in self.service_calls.items():
                latencies = self.service_latencies.get(service_name, [])
                if latencies:
                    sorted_lat = sorted(latencies)
                    svc_p50 = sorted_lat[len(sorted_lat) // 2]
                    svc_p99 = sorted_lat[int(len(sorted_lat) * 0.99)]
                    svc_avg = sum(latencies) / len(latencies)
                else:
                    svc_p50 = svc_p99 = svc_avg = 0.0

                svc_success_rate = (calls["success"] / calls["total"] * 100) if calls["total"] > 0 else 0.0

                services_stats[service_name] = {
                    "total": calls["total"],
                    "success": calls["success"],
                    "failed": calls["failed"],
                    "success_rate": round(svc_success_rate, 2),
                    "latency_avg_ms": round(svc_avg * 1000, 2),
                    "latency_p50_ms": round(svc_p50 * 1000, 2),
                    "latency_p99_ms": round(svc_p99 * 1000, 2)
                }

            return {
                "llm": {
                    "calls_total": self.llm_calls_total,
                    "calls_success": self.llm_calls_success,
                    "calls_failed": self.llm_calls_failed,
                    "success_rate": round(success_rate, 2),
                    "latency_avg_ms": round(avg * 1000, 2),
                    "latency_p50_ms": round(p50 * 1000, 2),
                    "latency_p99_ms": round(p99 * 1000, 2),
                    "error_counts": dict(self.error_counts)
                },
                "services": services_stats
            }


metrics = Metrics(settings.metrics_max_records)


def track_service_call(service_name: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """装饰器: 自动记录服务调用统计"""
    def decorator(func):
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            start_time = time.time()
            success = False
            try:
                result = await func(*args, **kwargs)
                success = True
                return result
            finally:
                latency = time.time() - start_time
                metrics.record_service_call(service_name, success, latency)

        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            start_time = time.time()
            success = False
            try:
                result = func(*args, **kwargs)
                success = True
                return result
            finally:
                latency = time.time() - start_time
                metrics.record_service_call(service_name, success, latency)

        return async_wrapper if asyncio.iscoroutinefunction(func) else sync_wrapper
    return decorator
