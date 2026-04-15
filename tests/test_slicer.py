"""slicer.py 单元测试"""
import pytest
from app.models.schemas import ASRSegment
from app.services.slicer import slice_segments
from app.core.exceptions import BadRequestException


def seg(start, end, text="x"):
    return ASRSegment(start_time=start, end_time=end, text=text)


# ── 正常情况 ──────────────────────────────────────────────────────────────────

def test_empty_segments():
    assert slice_segments([]) == []


def test_single_short_segment_becomes_one_slice():
    result = slice_segments([seg(0, 30)], window_seconds=60)
    assert len(result) == 1
    assert result[0].start_time == 0
    assert result[0].end_time == 30


def test_short_segments_merge_until_window():
    segments = [seg(0, 30), seg(30, 60), seg(60, 90)]
    result = slice_segments(segments, window_seconds=60)
    # 前两个合并达到60s，第三个单独成片
    assert len(result) == 2
    assert result[0].start_time == 0
    assert result[0].end_time == 60


def test_long_segment_becomes_own_slice():
    """单个 segment >= window_seconds 直接独立输出"""
    result = slice_segments([seg(0, 120)], window_seconds=60)
    assert len(result) == 1
    assert result[0].start_time == 0
    assert result[0].end_time == 120


def test_long_segment_flushes_bucket_first():
    """长 segment 前先刷出已积累的短 segment"""
    segments = [seg(0, 30, "短"), seg(30, 150, "长")]
    result = slice_segments(segments, window_seconds=60)
    assert len(result) == 2
    assert result[0].text == "短"
    assert result[1].text == "长"


def test_text_joined_with_space():
    segments = [seg(0, 30, "A"), seg(30, 60, "B")]
    result = slice_segments(segments, window_seconds=60)
    assert result[0].text == "A B"


def test_remaining_bucket_flushed_at_end():
    """末尾未满窗口的 bucket 也要输出"""
    segments = [seg(0, 20), seg(20, 40)]
    result = slice_segments(segments, window_seconds=60)
    assert len(result) == 1


def test_string_timestamps_accepted():
    segments = [ASRSegment(start_time="0.0", end_time="30.0", text="x")]
    result = slice_segments(segments, window_seconds=60)
    assert len(result) == 1


# ── 异常情况 ──────────────────────────────────────────────────────────────────

def test_invalid_time_format_raises():
    segments = [ASRSegment(start_time="abc", end_time="30", text="x")]
    with pytest.raises(BadRequestException):
        slice_segments(segments)


# ── 边界情况 ──────────────────────────────────────────────────────────────────

def test_segment_duration_exactly_window():
    """时长恰好等于 window_seconds 的 segment 作为长 segment 处理"""
    result = slice_segments([seg(0, 60)], window_seconds=60)
    assert len(result) == 1


def test_multiple_long_segments():
    segments = [seg(0, 120), seg(120, 240), seg(240, 360)]
    result = slice_segments(segments, window_seconds=60)
    assert len(result) == 3
