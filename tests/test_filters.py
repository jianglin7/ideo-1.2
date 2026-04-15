"""blacklist_filter.py 和 sensitive_filter.py 单元测试"""
import pytest
from unittest.mock import patch
from app.models.schemas import Slice, ASRSegment
from app.services import blacklist_filter, sensitive_filter


# ── blacklist_filter ──────────────────────────────────────────────────────────

def test_blacklist_filter_hit(sample_blacklist):
    slices = [Slice(start_time=0.0, end_time=30.0, text="这里有违禁词A出现")]
    with patch.object(blacklist_filter, "_store", sample_blacklist):
        hits = blacklist_filter.filter_slices(slices)
    assert len(hits) == 1
    assert hits[0].keywords[0].keyword == "违禁词A"


def test_blacklist_filter_no_hit(sample_blacklist):
    slices = [Slice(start_time=0.0, end_time=30.0, text="正常内容")]
    with patch.object(blacklist_filter, "_store", sample_blacklist):
        hits = blacklist_filter.filter_slices(slices)
    assert hits == []


def test_blacklist_filter_dedup_same_keyword(sample_blacklist):
    """同一关键词在同一切片中只记录一次"""
    slices = [Slice(start_time=0.0, end_time=30.0, text="违禁词A 违禁词A")]
    with patch.object(blacklist_filter, "_store", sample_blacklist):
        hits = blacklist_filter.filter_slices(slices)
    assert len(hits[0].keywords) == 1


def test_blacklist_add_category(sample_blacklist, tmp_path):
    with patch.object(blacklist_filter, "_store", sample_blacklist), \
         patch.object(blacklist_filter, "_persist_to_local"):
        result = blacklist_filter.add_category("新分类")
    assert any(c.name == "新分类" for c in result.categories)


def test_blacklist_add_keywords_dedup(sample_blacklist, tmp_path):
    with patch.object(blacklist_filter, "_store", sample_blacklist), \
         patch.object(blacklist_filter, "_persist_to_local"):
        result = blacklist_filter.add_keywords("违禁词", ["违禁词A", "新词"])
    cat = next(c for c in result.categories if c.name == "违禁词")
    assert cat.keywords.count("违禁词A") == 1
    assert "新词" in cat.keywords


def test_blacklist_add_keywords_missing_category(sample_blacklist, tmp_path):
    with patch.object(blacklist_filter, "_store", sample_blacklist), \
         patch.object(blacklist_filter, "_persist_to_local"):
        with pytest.raises(KeyError):
            blacklist_filter.add_keywords("不存在", ["kw"])


def test_blacklist_delete_keywords(sample_blacklist, tmp_path):
    with patch.object(blacklist_filter, "_store", sample_blacklist), \
         patch.object(blacklist_filter, "_persist_to_local"):
        result = blacklist_filter.delete_keywords("违禁词", ["违禁词A"])
    cat = next(c for c in result.categories if c.name == "违禁词")
    assert "违禁词A" not in cat.keywords


# ── sensitive_filter ──────────────────────────────────────────────────────────

def test_sensitive_filter_hit(sample_sensitive):
    segs = [ASRSegment(start_time=0.0, end_time=10.0, text="文本中有敏感词X")]
    with patch.object(sensitive_filter, "_store", sample_sensitive):
        hits = sensitive_filter.filter_slices(segs)
    assert len(hits) == 1
    assert hits[0].keywords[0].keyword == "敏感词X"


def test_sensitive_filter_no_hit(sample_sensitive):
    segs = [ASRSegment(start_time=0.0, end_time=10.0, text="正常文本")]
    with patch.object(sensitive_filter, "_store", sample_sensitive):
        hits = sensitive_filter.filter_slices(segs)
    assert hits == []


def test_sensitive_filter_dedup(sample_sensitive):
    segs = [ASRSegment(start_time=0.0, end_time=10.0, text="敏感词X 敏感词X")]
    with patch.object(sensitive_filter, "_store", sample_sensitive):
        hits = sensitive_filter.filter_slices(segs)
    assert len(hits[0].keywords) == 1


def test_mask_keywords():
    from app.services.sensitive_filter import _mask_keywords
    from app.models.schemas import SensitiveKeyword
    kws = [SensitiveKeyword(category="c", keyword="敏感")]
    result = _mask_keywords("这是敏感内容", kws)
    assert "敏感" not in result
    assert "[***]" in result
