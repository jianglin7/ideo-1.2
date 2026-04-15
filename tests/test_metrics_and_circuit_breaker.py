"""metrics.py 和 circuit_breaker.py 单元测试"""
import time
import pytest
from app.services.metrics import Metrics
from app.services.circuit_breaker import CircuitBreaker


# ── Metrics ───────────────────────────────────────────────────────────────────

def test_metrics_initial_state():
    m = Metrics()
    stats = m.get_stats()
    assert stats["llm"]["calls_total"] == 0
    assert stats["llm"]["success_rate"] == 0.0


def test_record_llm_success():
    m = Metrics()
    m.record_llm_call(success=True, latency=0.5)
    stats = m.get_stats()
    assert stats["llm"]["calls_total"] == 1
    assert stats["llm"]["calls_success"] == 1
    assert stats["llm"]["success_rate"] == 100.0


def test_record_llm_failure():
    m = Metrics()
    m.record_llm_call(success=False, latency=0.1, error_type="timeout")
    stats = m.get_stats()
    assert stats["llm"]["calls_failed"] == 1
    assert stats["llm"]["error_counts"]["timeout"] == 1


def test_latency_list_capped():
    m = Metrics()
    for i in range(Metrics.MAX_LATENCY_RECORDS + 10):
        m.record_llm_call(success=True, latency=0.1)
    assert len(m.llm_latencies) == Metrics.MAX_LATENCY_RECORDS


def test_record_service_call():
    m = Metrics()
    m.record_service_call("test_svc", success=True, latency=0.2)
    stats = m.get_stats()
    assert stats["services"]["test_svc"]["total"] == 1
    assert stats["services"]["test_svc"]["success"] == 1


def test_service_latency_capped():
    m = Metrics()
    for _ in range(Metrics.MAX_LATENCY_RECORDS + 5):
        m.record_service_call("svc", success=True, latency=0.1)
    assert len(m.service_latencies["svc"]) == Metrics.MAX_LATENCY_RECORDS


# ── CircuitBreaker ────────────────────────────────────────────────────────────

def test_circuit_breaker_initially_closed():
    cb = CircuitBreaker()
    assert cb.can_attempt() is True
    assert cb.is_open is False
    assert cb._state == CircuitBreaker.STATE_CLOSED


def test_circuit_breaker_opens_after_threshold(monkeypatch):
    monkeypatch.setattr("app.services.circuit_breaker.settings.circuit_breaker_failure_threshold", 3)
    cb = CircuitBreaker()
    cb.record_failure()
    cb.record_failure()
    assert cb.can_attempt() is True
    cb.record_failure()
    assert cb.is_open is True
    assert cb._state == CircuitBreaker.STATE_OPEN
    assert cb.can_attempt() is False


def test_circuit_breaker_resets_on_success(monkeypatch):
    monkeypatch.setattr("app.services.circuit_breaker.settings.circuit_breaker_failure_threshold", 2)
    cb = CircuitBreaker()
    cb.record_failure()
    cb.record_failure()
    assert cb.is_open is True
    cb.record_success()
    assert cb.is_open is False
    assert cb.failure_count == 0
    assert cb._state == CircuitBreaker.STATE_CLOSED


def test_circuit_breaker_half_open_after_timeout(monkeypatch):
    monkeypatch.setattr("app.services.circuit_breaker.settings.circuit_breaker_failure_threshold", 1)
    monkeypatch.setattr("app.services.circuit_breaker.settings.circuit_breaker_timeout_seconds", 0)
    cb = CircuitBreaker()
    cb.record_failure()
    assert cb._state == CircuitBreaker.STATE_OPEN
    # timeout=0 → 立即进入半开，放行一个探测请求
    assert cb.can_attempt() is True
    assert cb._state == CircuitBreaker.STATE_HALF_OPEN
    # 半开状态下第二个请求被拒绝
    assert cb.can_attempt() is False


def test_circuit_breaker_half_open_probe_success(monkeypatch):
    """半开探测成功 → 回到 closed"""
    monkeypatch.setattr("app.services.circuit_breaker.settings.circuit_breaker_failure_threshold", 1)
    monkeypatch.setattr("app.services.circuit_breaker.settings.circuit_breaker_timeout_seconds", 0)
    cb = CircuitBreaker()
    cb.record_failure()
    cb.can_attempt()  # 进入 half_open
    cb.record_success()
    assert cb._state == CircuitBreaker.STATE_CLOSED
    assert cb.can_attempt() is True


def test_circuit_breaker_half_open_probe_failure(monkeypatch):
    """半开探测失败 → 回到 open"""
    monkeypatch.setattr("app.services.circuit_breaker.settings.circuit_breaker_failure_threshold", 1)
    monkeypatch.setattr("app.services.circuit_breaker.settings.circuit_breaker_timeout_seconds", 0)
    cb = CircuitBreaker()
    cb.record_failure()
    cb.can_attempt()  # 进入 half_open
    cb.record_failure()
    assert cb._state == CircuitBreaker.STATE_OPEN


def test_circuit_breaker_get_status():
    cb = CircuitBreaker()
    status = cb.get_status()
    assert "is_open" in status
    assert "state" in status
    assert "failure_count" in status
    assert "last_failure_time" in status
    assert status["state"] == "closed"
