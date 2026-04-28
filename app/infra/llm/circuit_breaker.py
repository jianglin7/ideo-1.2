import time
import threading
from app.core.config import settings


class CircuitBreaker:
    """三态熔断器：closed → open → half_open → closed/open"""

    STATE_CLOSED = "closed"
    STATE_OPEN = "open"
    STATE_HALF_OPEN = "half_open"

    def __init__(self):
        self.failure_count = 0
        self.last_failure_time = 0
        self._state = self.STATE_CLOSED
        self._lock = threading.Lock()

    @property
    def is_open(self) -> bool:
        """向后兼容：open 或 half_open 都视为 '开启'"""
        with self._lock:
            return self._state != self.STATE_CLOSED

    def record_success(self):
        with self._lock:
            self.failure_count = 0
            self._state = self.STATE_CLOSED

    def record_failure(self):
        with self._lock:
            self.failure_count += 1
            self.last_failure_time = time.time()

            if self._state == self.STATE_HALF_OPEN:
                # 半开探测失败，重新打开
                self._state = self.STATE_OPEN
            elif self.failure_count >= settings.circuit_breaker.failure_threshold:
                self._state = self.STATE_OPEN

    def can_attempt(self) -> bool:
        with self._lock:
            if self._state == self.STATE_CLOSED:
                return True

            if self._state == self.STATE_OPEN:
                # 超时后转为半开，只放行一个探测请求
                if time.time() - self.last_failure_time > settings.circuit_breaker.timeout_seconds:
                    self._state = self.STATE_HALF_OPEN
                    return True
                return False

            # half_open: 已有探测请求在飞行中，拒绝其他请求
            return False

    def get_status(self) -> dict:
        """线程安全地获取熔断器状态"""
        with self._lock:
            return {
                "state": self._state,
                "is_open": self._state != self.STATE_CLOSED,
                "failure_count": self.failure_count,
                "last_failure_time": self.last_failure_time
            }


circuit_breaker = CircuitBreaker()
