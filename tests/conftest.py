"""共享 fixtures 和测试配置"""
import pytest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient

from app.models.schemas import (
    ASRSegment, Slice, SliceAnalysis, ScoringConfig,
    LexiconData, LexiconLevel1, LexiconLevel2,
    BlacklistData, BlacklistCategory,
    SensitiveData, SensitiveCategory,
)


# ── 基础数据 fixtures ─────────────────────────────────────────────────────────

@pytest.fixture
def basic_segments():
    return [
        ASRSegment(start_time=0.0, end_time=30.0, text="今天我们学习社会主义核心价值观"),
        ASRSegment(start_time=30.0, end_time=60.0, text="爱国主义是中华民族的精神支柱"),
        ASRSegment(start_time=60.0, end_time=90.0, text="这是普通的课堂内容"),
    ]


@pytest.fixture
def basic_slices():
    return [
        Slice(start_time=0.0, end_time=60.0, text="社会主义核心价值观 爱国主义"),
        Slice(start_time=60.0, end_time=120.0, text="普通内容"),
    ]


@pytest.fixture
def ideology_slice_analysis():
    return SliceAnalysis(
        start_time="0.0", end_time="60.0", text="社会主义核心价值观",
        has_ideology=True, dimensions=["爱国主义", "社会主义"],
        naturalness="高", summary="包含思政内容", evidence="关键词命中",
        highlights=["社会主义核心价值观"],
    )


@pytest.fixture
def non_ideology_slice_analysis():
    return SliceAnalysis(
        start_time="60.0", end_time="120.0", text="普通内容",
        has_ideology=False, dimensions=[], naturalness="低",
        summary="", evidence="未检测到思政相关关键词", highlights=[],
    )


@pytest.fixture
def default_scoring_config():
    return ScoringConfig()


@pytest.fixture
def sample_lexicon():
    return LexiconData(categories=[
        LexiconLevel1(name="爱国主义教育", children=[
            LexiconLevel2(name="核心价值观", keywords=["社会主义核心价值观", "爱国主义", "民族精神"]),
        ]),
        LexiconLevel1(name="党史教育", children=[
            LexiconLevel2(name="党的历史", keywords=["中国共产党", "长征精神"]),
        ]),
    ])


@pytest.fixture
def sample_blacklist():
    return BlacklistData(categories=[
        BlacklistCategory(name="违禁词", keywords=["违禁词A", "违禁词B"]),
    ])


@pytest.fixture
def sample_sensitive():
    return SensitiveData(categories=[
        SensitiveCategory(name="政治敏感", keywords=["敏感词X", "敏感词Y"]),
    ])


# ── App client fixture ────────────────────────────────────────────────────────

@pytest.fixture
def client(sample_lexicon, sample_blacklist, sample_sensitive):
    """返回 FastAPI TestClient，mock 掉外部依赖"""
    with patch("app.services.lexicon_filter._store", sample_lexicon), \
         patch("app.services.blacklist_filter._store", sample_blacklist), \
         patch("app.services.sensitive_filter._store", sample_sensitive):
        from app.main import app
        with TestClient(app, raise_server_exceptions=True) as c:
            yield c
