"""analyzer.py 单元测试"""
import pytest
from unittest.mock import patch, AsyncMock
from app.models.schemas import Slice
from app.services import analyzer


@pytest.mark.asyncio
async def test_analyze_slice_no_keyword_match(sample_lexicon):
    """未命中关键词，跳过 LLM 调用"""
    sl = Slice(start_time=0.0, end_time=60.0, text="普通课堂内容")
    with patch("app.services.lexicon_filter.filter_slice", return_value=[]):
        result = await analyzer._analyze_slice(sl)
    assert result.has_ideology is False
    assert result.evidence == "未检测到思政相关关键词"


@pytest.mark.asyncio
async def test_analyze_slice_keyword_match_llm_success(sample_lexicon):
    """命中关键词，LLM 返回成功"""
    sl = Slice(start_time=0.0, end_time=60.0, text="社会主义核心价值观")
    from app.services.lexicon_filter import MatchedKeyword
    matched = [MatchedKeyword("社会主义核心价值观", "爱国主义教育", "核心价值观")]

    llm_response = {
        "has_ideology": True,
        "naturalness": "高",
        "summary": "包含思政内容",
        "evidence": "关键词命中",
        "highlights": ["社会主义核心价值观"],
    }

    with patch("app.services.lexicon_filter.filter_slice", return_value=matched), \
         patch("app.services.analyzer.llm_client.call_llm", new_callable=AsyncMock, return_value=llm_response):
        result = await analyzer._analyze_slice(sl)

    assert result.has_ideology is True
    assert result.naturalness == "高"
    assert "核心价值观" in result.dimensions


@pytest.mark.asyncio
async def test_analyze_slice_llm_failure_degrades(sample_lexicon):
    """LLM 调用失败，降级处理"""
    sl = Slice(start_time=0.0, end_time=60.0, text="社会主义核心价值观")
    from app.services.lexicon_filter import MatchedKeyword
    matched = [MatchedKeyword("社会主义核心价值观", "爱国主义教育", "核心价值观")]

    with patch("app.services.lexicon_filter.filter_slice", return_value=matched), \
         patch("app.services.analyzer.llm_client.call_llm", new_callable=AsyncMock, side_effect=Exception("LLM error")):
        result = await analyzer._analyze_slice(sl)

    assert result.has_ideology is False
    assert "LLM 调用失败" in result.evidence


@pytest.mark.asyncio
async def test_analyze_slice_llm_invalid_response(sample_lexicon):
    """LLM 返回非字典类型"""
    sl = Slice(start_time=0.0, end_time=60.0, text="社会主义核心价值观")
    from app.services.lexicon_filter import MatchedKeyword
    matched = [MatchedKeyword("社会主义核心价值观", "爱国主义教育", "核心价值观")]

    with patch("app.services.lexicon_filter.filter_slice", return_value=matched), \
         patch("app.services.analyzer.llm_client.call_llm", new_callable=AsyncMock, return_value="invalid"):
        result = await analyzer._analyze_slice(sl)

    assert result.has_ideology is False
    assert "LLM 返回格式错误" in result.evidence


@pytest.mark.asyncio
async def test_analyze_slice_naturalness_validation():
    """naturalness 字段验证"""
    sl = Slice(start_time=0.0, end_time=60.0, text="社会主义核心价值观")
    from app.services.lexicon_filter import MatchedKeyword
    matched = [MatchedKeyword("社会主义核心价值观", "爱国主义教育", "核心价值观")]

    llm_response = {"has_ideology": True, "naturalness": "invalid"}

    with patch("app.services.lexicon_filter.filter_slice", return_value=matched), \
         patch("app.services.analyzer.llm_client.call_llm", new_callable=AsyncMock, return_value=llm_response):
        result = await analyzer._analyze_slice(sl)

    assert result.naturalness == "低"  # 默认值


@pytest.mark.asyncio
async def test_analyze_slices_batch_processing(sample_lexicon):
    """批量处理切片"""
    slices = [Slice(start_time=i*60.0, end_time=(i+1)*60.0, text="text") for i in range(5)]

    with patch("app.services.lexicon_filter.filter_slice", return_value=[]), \
         patch("app.services.analyzer.settings.llm_max_concurrency", 2):
        results = await analyzer.analyze_slices(slices)

    assert len(results) == 5
