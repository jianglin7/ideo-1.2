import time
import threading
from app.core.config import settings


class CircuitBreaker:
    def __init__(self):
        self.failure_count = 0
        self.last_failure_time = 0
        self.is_open = False
        self._lock = threading.Lock()

    def record_success(self):
        with self._lock:
            self.failure_count = 0
            self.is_open = False

    def record_failure(self):
        with self._lock:
            self.failure_count += 1
            self.last_failure_time = time.time()

            if self.failure_count >= settings.circuit_breaker_failure_threshold:
                self.is_open = True

    def can_attempt(self) -> bool:
        with self._lock:
            if not self.is_open:
                return True

            # 检查是否超过超时时间，尝试半开状态
            if time.time() - self.last_failure_time > settings.circuit_breaker_timeout_seconds:
                self.is_open = False
                self.failure_count = 0
                return True

            return False

    def get_status(self) -> dict:
        """线程安全地获取熔断器状态"""
        with self._lock:
            return {
                "is_open": self.is_open,
                "failure_count": self.failure_count,
                "last_failure_time": self.last_failure_time
            }


circuit_breaker = CircuitBreaker()
