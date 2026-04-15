"""scorer.py 单元测试"""
import pytest
from app.models.schemas import SliceAnalysis, ScoringConfig
from app.services.scorer import compute_score, _merged_seconds


def make_slice(start, end, has_ideology=True, naturalness="高", dimensions=None):
    return SliceAnalysis(
        start_time=str(start), end_time=str(end), text="x",
        has_ideology=has_ideology, naturalness=naturalness,
        dimensions=dimensions or ["爱国主义"], summary="", evidence="", highlights=[],
    )


cfg = ScoringConfig(
    weight_density=50.0, weight_quality=30.0, weight_breadth=20.0,
    density_baseline_sec=180.0, breadth_baseline_count=2,
)


# ── _merged_seconds ───────────────────────────────────────────────────────────

def test_merged_seconds_empty():
    assert _merged_seconds([]) == 0.0


def test_merged_seconds_no_overlap():
    slices = [make_slice(0, 60), make_slice(120, 180)]
    assert _merged_seconds(slices) == 120.0


def test_merged_seconds_with_overlap():
    slices = [make_slice(0, 100), make_slice(80, 150)]
    assert _merged_seconds(slices) == 150.0


def test_merged_seconds_contained():
    slices = [make_slice(0, 200), make_slice(50, 100)]
    assert _merged_seconds(slices) == 200.0


# ── compute_score ─────────────────────────────────────────────────────────────

def test_no_ideology_slices_all_zero():
    slices = [make_slice(0, 60, has_ideology=False)]
    score = compute_score(slices, 180.0, cfg)
    assert score.d1_density == 0.0
    assert score.d2_quality == 0.0
    assert score.d3_breadth == 0.0
    assert score.total == 0.0


def test_d1_capped_at_100():
    slices = [make_slice(0, 600)]  # 远超 baseline
    score = compute_score(slices, 600.0, cfg)
    assert score.d1_density == 100.0


def test_d2_quality_high():
    slices = [make_slice(0, 60, naturalness="高")]
    score = compute_score(slices, 180.0, cfg)
    assert score.d2_quality == 100.0


def test_d2_quality_medium():
    slices = [make_slice(0, 60, naturalness="中")]
    score = compute_score(slices, 180.0, cfg)
    assert score.d2_quality == 60.0


def test_d2_quality_low():
    slices = [make_slice(0, 60, naturalness="低")]
    score = compute_score(slices, 180.0, cfg)
    assert score.d2_quality == 20.0


def test_d3_breadth_multiple_dims():
    slices = [make_slice(0, 60, dimensions=["爱国主义", "党史教育"])]
    score = compute_score(slices, 180.0, cfg)
    assert score.d3_breadth == 100.0  # 2 dims == baseline


def test_d3_breadth_capped_at_100():
    slices = [make_slice(0, 60, dimensions=["A", "B", "C", "D"])]
    score = compute_score(slices, 180.0, cfg)
    assert score.d3_breadth == 100.0


def test_total_weighted_average():
    slices = [make_slice(0, 180, naturalness="高", dimensions=["A", "B"])]
    score = compute_score(slices, 180.0, cfg)
    # d1=100, d2=100, d3=100 → total=100
    assert score.total == 100.0


def test_score_rounded_to_2_decimals():
    slices = [make_slice(0, 100, naturalness="中", dimensions=["A"])]
    score = compute_score(slices, 180.0, cfg)
    assert score.d1_density == round(score.d1_density, 2)
    assert score.d2_quality == round(score.d2_quality, 2)
