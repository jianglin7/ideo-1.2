"""Pydantic schema 模型测试"""
import pytest
from pydantic import ValidationError
from app.models.schemas import (
    ASRSegment, ASRInput, ScoringConfig, SliceAnalysis,
    LexiconLevel2, BlacklistCategory, StanceCheckRequest,
    ValueJudgmentRequest, SensitiveCheckRequest,
)


# ── ASRSegment ────────────────────────────────────────────────────────────────

def test_asr_segment_float_times():
    seg = ASRSegment(start_time=0.0, end_time=10.0, text="hello")
    assert seg.start_time == 0.0


def test_asr_segment_string_times():
    seg = ASRSegment(start_time="0.0", end_time="10.0", text="hello")
    assert seg.start_time == "0.0"


# ── ASRInput ──────────────────────────────────────────────────────────────────

def test_asr_input_default_window():
    inp = ASRInput(segments=[])
    assert inp.window_seconds == 60


def test_asr_input_window_must_be_positive():
    with pytest.raises(ValidationError):
        ASRInput(segments=[], window_seconds=0)


# ── ScoringConfig ─────────────────────────────────────────────────────────────

def test_scoring_config_defaults():
    cfg = ScoringConfig()
    assert cfg.weight_density == 50.0
    assert cfg.density_baseline_sec == 180.0
    assert cfg.breadth_baseline_count == 2


def test_scoring_config_negative_weight_rejected():
    with pytest.raises(ValidationError):
        ScoringConfig(weight_density=-1)


def test_scoring_config_zero_baseline_rejected():
    with pytest.raises(ValidationError):
        ScoringConfig(density_baseline_sec=0)


# ── SliceAnalysis ─────────────────────────────────────────────────────────────

def test_slice_analysis_naturalness_literal():
    sa = SliceAnalysis(
        start_time="0", end_time="10", has_ideology=True, naturalness="高"
    )
    assert sa.naturalness == "高"


def test_slice_analysis_invalid_naturalness():
    with pytest.raises(ValidationError):
        SliceAnalysis(
            start_time="0", end_time="10", has_ideology=True, naturalness="超高"
        )


# ── LexiconLevel2 keyword 自动转换 ───────────────────────────────────────────

def test_lexicon_level2_int_keywords_converted():
    l2 = LexiconLevel2(name="test", keywords=[123, "abc"])
    assert l2.keywords == ["123", "abc"]


# ── BlacklistCategory keyword 自动转换 ────────────────────────────────────────

def test_blacklist_category_int_keywords_converted():
    cat = BlacklistCategory(name="test", keywords=[456, "def"])
    assert cat.keywords == ["456", "def"]


# ── StanceCheckRequest ────────────────────────────────────────────────────────

def test_stance_request_default_sensitivity():
    req = StanceCheckRequest(segments=[])
    assert req.sensitivity == "均衡模式"


# ── ValueJudgmentRequest ─────────────────────────────────────────────────────

def test_value_judgment_default_window():
    req = ValueJudgmentRequest(segments=[])
    assert req.window_seconds == 60.0


# ── SensitiveCheckRequest ────────────────────────────────────────────────────

def test_sensitive_request_default_no_secondary():
    req = SensitiveCheckRequest(segments=[])
    assert req.secondary_check is False
