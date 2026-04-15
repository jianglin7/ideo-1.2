"""lexicon_filter.py 单元测试"""
import pytest
from unittest.mock import patch, MagicMock
from app.models.schemas import LexiconData, LexiconLevel1, LexiconLevel2
from app.services import lexicon_filter


@pytest.fixture(autouse=True)
def reset_store(sample_lexicon):
    """每个测试前重置词库状态"""
    with patch.object(lexicon_filter, "_store", sample_lexicon):
        yield


# ── filter_slice ──────────────────────────────────────────────────────────────

def test_filter_slice_hit(sample_lexicon):
    with patch.object(lexicon_filter, "_store", sample_lexicon):
        result = lexicon_filter.filter_slice("今天学习社会主义核心价值观的内容")
    assert len(result) == 1
    assert result[0].keyword == "社会主义核心价值观"
    assert result[0].level1 == "爱国主义教育"
    assert result[0].level2 == "核心价值观"


def test_filter_slice_no_hit(sample_lexicon):
    with patch.object(lexicon_filter, "_store", sample_lexicon):
        result = lexicon_filter.filter_slice("今天天气很好")
    assert result == []


def test_filter_slice_multiple_hits(sample_lexicon):
    with patch.object(lexicon_filter, "_store", sample_lexicon):
        result = lexicon_filter.filter_slice("爱国主义和中国共产党的历史")
    keywords = [m.keyword for m in result]
    assert "爱国主义" in keywords
    assert "中国共产党" in keywords


# ── CRUD ──────────────────────────────────────────────────────────────────────

def test_add_category(sample_lexicon):
    with patch.object(lexicon_filter, "_store", sample_lexicon), \
         patch.object(lexicon_filter, "_persist_to_local"):
        result = lexicon_filter.add_category("新分类")
    assert any(l1.name == "新分类" for l1 in result.categories)


def test_add_category_idempotent(sample_lexicon):
    with patch.object(lexicon_filter, "_store", sample_lexicon), \
         patch.object(lexicon_filter, "_persist_to_local"):
        lexicon_filter.add_category("爱国主义教育")
        result = lexicon_filter.add_category("爱国主义教育")
    count = sum(1 for l1 in result.categories if l1.name == "爱国主义教育")
    assert count == 1


def test_delete_category(sample_lexicon):
    with patch.object(lexicon_filter, "_store", sample_lexicon), \
         patch.object(lexicon_filter, "_persist_to_local"):
        result = lexicon_filter.delete_category("党史教育")
    assert not any(l1.name == "党史教育" for l1 in result.categories)


def test_upsert_level2_new(sample_lexicon):
    with patch.object(lexicon_filter, "_store", sample_lexicon), \
         patch.object(lexicon_filter, "_persist_to_local"):
        result = lexicon_filter.upsert_level2("爱国主义教育", "新二级", ["关键词1"])
    l1 = next(l for l in result.categories if l.name == "爱国主义教育")
    assert any(l2.name == "新二级" for l2 in l1.children)


def test_upsert_level2_nonexistent_l1_raises(sample_lexicon):
    with patch.object(lexicon_filter, "_store", sample_lexicon), \
         patch.object(lexicon_filter, "_persist_to_local"):
        with pytest.raises(KeyError):
            lexicon_filter.upsert_level2("不存在", "子分类", ["kw"])


def test_add_keywords_deduplication(sample_lexicon):
    with patch.object(lexicon_filter, "_store", sample_lexicon), \
         patch.object(lexicon_filter, "_persist_to_local"):
        result = lexicon_filter.add_keywords("爱国主义教育", "核心价值观", ["爱国主义", "新词"])
    l1 = next(l for l in result.categories if l.name == "爱国主义教育")
    l2 = next(l for l in l1.children if l.name == "核心价值观")
    assert l2.keywords.count("爱国主义") == 1
    assert "新词" in l2.keywords


def test_delete_keywords(sample_lexicon):
    with patch.object(lexicon_filter, "_store", sample_lexicon), \
         patch.object(lexicon_filter, "_persist_to_local"):
        result = lexicon_filter.delete_keywords("爱国主义教育", "核心价值观", ["爱国主义"])
    l1 = next(l for l in result.categories if l.name == "爱国主义教育")
    l2 = next(l for l in l1.children if l.name == "核心价值观")
    assert "爱国主义" not in l2.keywords
