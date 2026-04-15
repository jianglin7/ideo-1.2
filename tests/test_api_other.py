"""API routes 集成测试 - 黑名单、敏感词、立场研判、价值观判断"""
import pytest
from unittest.mock import patch, AsyncMock
from fastapi.testclient import TestClient


@pytest.fixture
def api_client(sample_lexicon, sample_blacklist, sample_sensitive):
    with patch("app.services.lexicon_filter._load_seed", return_value=sample_lexicon), \
         patch("app.services.blacklist_filter._load_seed", return_value=sample_blacklist), \
         patch("app.services.sensitive_filter._load_seed", return_value=sample_sensitive), \
         patch("app.services.lexicon_filter._store", sample_lexicon), \
         patch("app.services.blacklist_filter._store", sample_blacklist), \
         patch("app.services.sensitive_filter._store", sample_sensitive):
        from app.main import app
        with TestClient(app) as c:
            yield c


# ── 黑名单 ────────────────────────────────────────────────────────────────────

def test_get_blacklist(api_client):
    resp = api_client.get("/v1/blacklist")
    assert resp.status_code == 200
    assert "categories" in resp.json()


def test_blacklist_check_empty_segments(api_client):
    resp = api_client.post("/v1/blacklist/check", json={"segments": []})
    assert resp.status_code == 400


def test_blacklist_check_success(api_client):
    resp = api_client.post("/v1/blacklist/check", json={
        "segments": [{"start_time": 0, "end_time": 30, "text": "正常内容"}],
        "window_seconds": 60,
    })
    assert resp.status_code == 200
    assert "hits" in resp.json()


def test_blacklist_check_with_hit(api_client):
    resp = api_client.post("/v1/blacklist/check", json={
        "segments": [{"start_time": 0, "end_time": 30, "text": "包含违禁词A的内容"}],
        "window_seconds": 60,
    })
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["hits"]) >= 1


# ── 敏感词 ────────────────────────────────────────────────────────────────────

def test_get_sensitive(api_client):
    resp = api_client.get("/v1/sensitive")
    assert resp.status_code == 200
    assert "categories" in resp.json()


def test_sensitive_check_empty_segments(api_client):
    resp = api_client.post("/v1/sensitive/check", json={"segments": []})
    assert resp.status_code == 400


def test_sensitive_check_empty_text(api_client):
    resp = api_client.post("/v1/sensitive/check", json={
        "segments": [{"start_time": 0, "end_time": 10, "text": "  "}]
    })
    assert resp.status_code == 400


def test_sensitive_check_text_too_long(api_client):
    resp = api_client.post("/v1/sensitive/check", json={
        "segments": [{"start_time": 0, "end_time": 10, "text": "x" * 5001}]
    })
    assert resp.status_code == 400


def test_sensitive_check_success(api_client):
    resp = api_client.post("/v1/sensitive/check", json={
        "segments": [{"start_time": 0, "end_time": 10, "text": "正常内容"}],
    })
    assert resp.status_code == 200
    assert resp.json()["hits"] == []


def test_sensitive_check_with_hit(api_client):
    resp = api_client.post("/v1/sensitive/check", json={
        "segments": [{"start_time": 0, "end_time": 10, "text": "包含敏感词X的内容"}],
    })
    assert resp.status_code == 200
    assert len(resp.json()["hits"]) >= 1


# ── 立场研判 ──────────────────────────────────────────────────────────────────

def test_stance_check_empty_segments(api_client):
    resp = api_client.post("/v1/ideology-stance/check", json={"segments": []})
    assert resp.status_code == 400


def test_stance_check_empty_text(api_client):
    resp = api_client.post("/v1/ideology-stance/check", json={
        "segments": [{
            "start_time": 0, "end_time": 10, "text": "  ",
            "rule": {"name": "r", "definition": "d"}
        }]
    })
    assert resp.status_code == 400


def test_stance_check_empty_rule_name(api_client):
    resp = api_client.post("/v1/ideology-stance/check", json={
        "segments": [{
            "start_time": 0, "end_time": 10, "text": "hello",
            "rule": {"name": "  ", "definition": "d"}
        }]
    })
    assert resp.status_code == 400


def test_stance_check_negative_time(api_client):
    resp = api_client.post("/v1/ideology-stance/check", json={
        "segments": [{
            "start_time": -1, "end_time": 10, "text": "hello",
            "rule": {"name": "r", "definition": "d"}
        }]
    })
    assert resp.status_code == 400


def test_stance_check_start_ge_end(api_client):
    resp = api_client.post("/v1/ideology-stance/check", json={
        "segments": [{
            "start_time": 10, "end_time": 5, "text": "hello",
            "rule": {"name": "r", "definition": "d"}
        }]
    })
    assert resp.status_code == 400


def test_stance_check_success(api_client):
    from app.models.schemas import StanceCheckResult
    mock_result = StanceCheckResult(
        rule_name="r", is_violation=False, confidence="低", evidence="无违规"
    )
    with patch("app.services.stance_checker.check_stance", new_callable=AsyncMock, return_value=mock_result):
        resp = api_client.post("/v1/ideology-stance/check", json={
            "segments": [{
                "start_time": 0, "end_time": 10, "text": "hello",
                "rule": {"name": "r", "definition": "d"}
            }],
            "sensitivity": "均衡模式",
        })
    assert resp.status_code == 200
    assert len(resp.json()["results"]) == 1


# ── 价值观判断 ────────────────────────────────────────────────────────────────

def test_value_judgment_empty_segments(api_client):
    resp = api_client.post("/v1/value-judgment/check", json={
        "segments": [], "course_name": "test"
    })
    assert resp.status_code == 400


def test_value_judgment_empty_text(api_client):
    resp = api_client.post("/v1/value-judgment/check", json={
        "segments": [{"start_time": 0, "end_time": 10, "text": "  "}],
    })
    assert resp.status_code == 400


def test_value_judgment_negative_time(api_client):
    resp = api_client.post("/v1/value-judgment/check", json={
        "segments": [{"start_time": -1, "end_time": 10, "text": "hello"}],
    })
    assert resp.status_code == 400


def test_value_judgment_start_ge_end(api_client):
    resp = api_client.post("/v1/value-judgment/check", json={
        "segments": [{"start_time": 10, "end_time": 5, "text": "hello"}],
    })
    assert resp.status_code == 400


def test_value_judgment_window_too_large(api_client):
    resp = api_client.post("/v1/value-judgment/check", json={
        "segments": [{"start_time": 0, "end_time": 10, "text": "hello"}],
        "window_seconds": 601,
    })
    assert resp.status_code == 400


def test_value_judgment_success(api_client):
    from app.models.schemas import ValueJudgmentResult, UsageInfo
    mock_result = ValueJudgmentResult(abnormal=False, info=[])
    mock_usage = UsageInfo(prompt_tokens=0, completion_tokens=0, total_tokens=0)

    with patch("app.services.value_judgment.run_value_judgment_pipeline",
               new_callable=AsyncMock, return_value=(mock_result, mock_usage)):
        resp = api_client.post("/v1/value-judgment/check", json={
            "segments": [{"start_time": 0, "end_time": 10, "text": "hello"}],
        })
    assert resp.status_code == 200
    assert resp.json()["result"]["abnormal"] is False
