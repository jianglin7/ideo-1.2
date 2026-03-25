import time
from app.core.config import settings


class CircuitBreaker:
    def __init__(self):
        self.failure_count = 0
        self.last_failure_time = 0
        self.is_open = False

    def record_success(self):
        self.failure_count = 0
        self.is_open = False

    def record_failure(self):
        self.failure_count += 1
        self.last_failure_time = time.time()

        if self.failure_count >= settings.circuit_breaker_failure_threshold:
            self.is_open = True

    def can_attempt(self) -> bool:
        if not self.is_open:
            return True

        # 检查是否超过超时时间，尝试半开状态
        if time.time() - self.last_failure_time > settings.circuit_breaker_timeout_seconds:
            self.is_open = False
            self.failure_count = 0
            return True

        return False


circuit_breaker = CircuitBreaker()
