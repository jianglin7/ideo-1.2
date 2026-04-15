"""API routes 集成测试 - 思政分析"""
import pytest
from unittest.mock import patch, AsyncMock, PropertyMock
from fastapi.testclient import TestClient
from app.models.schemas import SliceAnalysis, ScoreDetail


@pytest.fixture
def analysis_client(sample_lexicon, sample_blacklist, sample_sensitive):
    with patch("app.services.lexicon_filter._load_seed", return_value=sample_lexicon), \
         patch("app.services.blacklist_filter._load_seed", return_value=sample_blacklist), \
         patch("app.services.sensitive_filter._load_seed", return_value=sample_sensitive), \
         patch("app.services.lexicon_filter._store", sample_lexicon), \
         patch("app.services.blacklist_filter._store", sample_blacklist), \
         patch("app.services.sensitive_filter._store", sample_sensitive):
        from app.main import app
        with TestClient(app) as c:
            yield c


# ── POST /v1/ideology-analysis/run ────────────────────────────────────────────

def test_run_analysis_empty_segments(analysis_client):
    resp = analysis_client.post("/v1/ideology-analysis/run", json={"segments": []})
    assert resp.status_code == 400


def test_run_analysis_too_many_segments(analysis_client):
    segs = [{"start_time": i, "end_time": i + 1, "text": "x"} for i in range(10001)]
    resp = analysis_client.post("/v1/ideology-analysis/run", json={"segments": segs})
    assert resp.status_code == 400


def test_run_analysis_segment_text_too_long(analysis_client):
    resp = analysis_client.post("/v1/ideology-analysis/run", json={
        "segments": [{"start_time": 0, "end_time": 10, "text": "x" * 5001}]
    })
    assert resp.status_code == 400


def test_run_analysis_empty_text(analysis_client):
    resp = analysis_client.post("/v1/ideology-analysis/run", json={
        "segments": [{"start_time": 0, "end_time": 10, "text": "  "}]
    })
    assert resp.status_code == 400


def test_run_analysis_negative_time(analysis_client):
    resp = analysis_client.post("/v1/ideology-analysis/run", json={
        "segments": [{"start_time": -1, "end_time": 10, "text": "hello"}]
    })
    assert resp.status_code == 400


def test_run_analysis_start_ge_end(analysis_client):
    resp = analysis_client.post("/v1/ideology-analysis/run", json={
        "segments": [{"start_time": 10, "end_time": 10, "text": "hello"}]
    })
    assert resp.status_code == 400


def test_run_analysis_window_too_large(analysis_client):
    resp = analysis_client.post("/v1/ideology-analysis/run", json={
        "segments": [{"start_time": 0, "end_time": 10, "text": "hello"}],
        "window_seconds": 601,
    })
    assert resp.status_code == 400


def test_run_analysis_success(analysis_client):
    mock_results = [
        SliceAnalysis(
            start_time="0.0", end_time="60.0", text="社会主义核心价值观",
            has_ideology=False, dimensions=[], naturalness="低",
            summary="", evidence="未检测到", highlights=[],
        )
    ]
    with patch("app.services.analyzer.analyze_slices", new_callable=AsyncMock, return_value=mock_results):
        resp = analysis_client.post("/v1/ideology-analysis/run", json={
            "segments": [{"start_time": 0, "end_time": 60, "text": "社会主义核心价值观"}],
            "window_seconds": 60,
        })
    assert resp.status_code == 200
    data = resp.json()
    assert "score" in data
    assert "ideology_slices" in data


def test_run_analysis_circuit_breaker_open(analysis_client):
    from app.services.circuit_breaker import CircuitBreaker
    with patch.object(CircuitBreaker, "is_open", new_callable=PropertyMock, return_value=True):
        resp = analysis_client.post("/v1/ideology-analysis/run", json={
            "segments": [{"start_time": 0, "end_time": 60, "text": "hello"}],
        })
    assert resp.status_code == 503


# ── GET /v1/ideology-analysis/metrics ─────────────────────────────────────────

def test_get_metrics(analysis_client):
    resp = analysis_client.get("/v1/ideology-analysis/metrics")
    assert resp.status_code == 200
    assert "llm" in resp.json()


# ── GET /v1/ideology-analysis/circuit-breaker ─────────────────────────────────

def test_get_circuit_breaker(analysis_client):
    resp = analysis_client.get("/v1/ideology-analysis/circuit-breaker")
    assert resp.status_code == 200
    assert "is_open" in resp.json()


# ── 词库 CRUD ─────────────────────────────────────────────────────────────────

def test_get_lexicon(analysis_client):
    resp = analysis_client.get("/v1/ideology-analysis/lexicon")
    assert resp.status_code == 200
    assert "categories" in resp.json()


def test_replace_lexicon(analysis_client):
    with patch("app.services.lexicon_filter.replace_all") as mock_replace:
        from app.models.schemas import LexiconData
        mock_replace.return_value = LexiconData(categories=[])
        resp = analysis_client.put("/v1/ideology-analysis/lexicon", json={"categories": []})
    assert resp.status_code == 200
