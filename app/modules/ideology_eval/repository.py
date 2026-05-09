import logging
import threading
from typing import NamedTuple
from app.models.schemas import IdeologyLexiconData, IdeologyLexiconCategory, IdeologyLexiconDimension
from app.core.config import settings
from app.shared.repository_io import fetch_remote_model, load_local_model, persist_model_to_local

logger = logging.getLogger(__name__)

# ── 内存存储，启动时从 Java 端或种子文件加载 ──────────────────────────────────

_store_lock = threading.RLock()
_lexicon_source = "未知"  # 记录词库来源


def _load_seed() -> IdeologyLexiconData:
    global _lexicon_source
    url = settings.ideology_lexicon_source_url
    if url:
        try:
            data = fetch_remote_model(
                url=url,
                model_validate=IdeologyLexiconData.model_validate,
                entity_name="词库",
                logger=logger,
                count_getter=lambda x: len(x.categories),
                count_label="个一级分类",
            )
            _lexicon_source = f"远程: {url}"
            persist_model_to_local(
                data=data,
                local_path=settings.ideology_lexicon_seed_path,
                entity_name="词库",
                logger=logger,
                success_verb="保存",
            )
            return data
        except Exception as e:
            logger.warning("词库远端加载失败（%s: %s），降级读本地种子文件", url, e)

    data, source = load_local_model(
        local_path=settings.ideology_lexicon_seed_path,
        model_validate=IdeologyLexiconData.model_validate,
        empty_factory=IdeologyLexiconData,
        entity_name="词库",
        logger=logger,
        count_getter=lambda x: len(x.categories),
        count_label="个一级分类",
    )
    _lexicon_source = source
    return data


_store: IdeologyLexiconData = _load_seed()


class MatchedKeyword(NamedTuple):
    keyword: str
    level1: str
    level2: str


def _flatten(data: IdeologyLexiconData) -> list[MatchedKeyword]:
    result = []
    for l1 in data.categories:
        for l2 in l1.children:
            for kw in l2.keywords:
                result.append(MatchedKeyword(kw, l1.name, l2.name))
    return result


def build_lexicon_context(max_keywords_per_level2: int = 3) -> str:
    """构建紧凑的词库分类摘要，注入提示词。
    策略：列出一级/二级分类名称 + 每个二级分类最多 max_keywords_per_level2 个示例关键词，避免全量放入。
    """
    with _store_lock:
        lines = []
        for l1 in _store.categories:
            parts = []
            for l2 in l1.children:
                sample = l2.keywords[:max_keywords_per_level2]
                kw_str = "、".join(sample) + ("…" if len(l2.keywords) > max_keywords_per_level2 else "")
                parts.append(f"{l2.name}（{kw_str}）" if kw_str else l2.name)
            lines.append(f"▸ {l1.name}：{'、'.join(parts)}")
        return "\n".join(lines) if lines else "（词库为空）"


def filter_slice(text: str) -> list[MatchedKeyword]:
    """返回文本中命中的关键词列表（含一级/二级分类），空列表表示未命中。"""
    with _store_lock:
        matched = [m for m in _flatten(_store) if m.keyword in text]
        if matched:
            logger.info(f"词库匹配 [来源: {_lexicon_source}] 命中 {len(matched)} 个关键词")
        return matched


# ── CRUD（操作内存，自动持久化到本地文件）──────────────────────────────────────

def _persist_to_local() -> None:
    """持久化当前词库到本地文件"""
    persist_model_to_local(
        data=_store,
        local_path=settings.ideology_lexicon_seed_path,
        entity_name="词库",
        logger=logger,
        success_verb="持久化",
    )


def get_data() -> IdeologyLexiconData:
    with _store_lock:
        return _store


def add_category(name: str) -> IdeologyLexiconData:
    with _store_lock:
        if not any(l1.name == name for l1 in _store.categories):
            _store.categories.append(IdeologyLexiconCategory(name=name))
        _persist_to_local()
        return _store


def delete_category(l1_name: str) -> IdeologyLexiconData:
    with _store_lock:
        _store.categories = [l1 for l1 in _store.categories if l1.name != l1_name]
        _persist_to_local()
        return _store


def upsert_level2(l1_name: str, l2_name: str, keywords: list[str]) -> IdeologyLexiconData:
    with _store_lock:
        for l1 in _store.categories:
            if l1.name == l1_name:
                for l2 in l1.children:
                    if l2.name == l2_name:
                        l2.keywords = list(dict.fromkeys(l2.keywords + keywords))
                        _persist_to_local()
                        return _store
                l1.children.append(IdeologyLexiconDimension(name=l2_name, keywords=keywords))
                _persist_to_local()
                return _store
        raise KeyError(f"一级分类 '{l1_name}' 不存在")


def delete_level2(l1_name: str, l2_name: str) -> IdeologyLexiconData:
    with _store_lock:
        for l1 in _store.categories:
            if l1.name == l1_name:
                l1.children = [l2 for l2 in l1.children if l2.name != l2_name]
                _persist_to_local()
                return _store
        raise KeyError(f"一级分类 '{l1_name}' 不存在")


def add_keywords(l1_name: str, l2_name: str, keywords: list[str]) -> IdeologyLexiconData:
    with _store_lock:
        for l1 in _store.categories:
            if l1.name == l1_name:
                for l2 in l1.children:
                    if l2.name == l2_name:
                        l2.keywords = list(dict.fromkeys(l2.keywords + keywords))
                        _persist_to_local()
                        return _store
                raise KeyError(f"二级分类 '{l2_name}' 不存在")
        raise KeyError(f"一级分类 '{l1_name}' 不存在")


def delete_keywords(l1_name: str, l2_name: str, keywords: list[str]) -> IdeologyLexiconData:
    kw_set = set(keywords)
    with _store_lock:
        for l1 in _store.categories:
            if l1.name == l1_name:
                for l2 in l1.children:
                    if l2.name == l2_name:
                        l2.keywords = [k for k in l2.keywords if k not in kw_set]
                        _persist_to_local()
                        return _store
                raise KeyError(f"二级分类 '{l2_name}' 不存在")
        raise KeyError(f"一级分类 '{l1_name}' 不存在")


def replace_all(categories: list[IdeologyLexiconCategory]) -> IdeologyLexiconData:
    with _store_lock:
        _store.categories = categories
        _persist_to_local()
        return _store


def reload_from_source() -> IdeologyLexiconData:
    """从远端或本地重新加载词库，用于 Webhook 触发刷新。"""
    global _store, _lexicon_source
    try:
        # 尝试从远程加载
        url = settings.ideology_lexicon_source_url
        if url:
            new_data = fetch_remote_model(
                url=url,
                model_validate=IdeologyLexiconData.model_validate,
                entity_name="词库",
                logger=logger,
                count_getter=lambda x: len(x.categories),
                count_label="个一级分类",
            )

            # 更新内存并持久化（在锁内完成，保证一致性）
            with _store_lock:
                _store = new_data
                _lexicon_source = f"远程: {url}"
                _persist_to_local()

            logger.info(f"词库已从远程加载并保存到本地")
            return _store
        else:
            # 无远程 URL，从本地重新加载
            new_data, source = load_local_model(
                local_path=settings.ideology_lexicon_seed_path,
                model_validate=IdeologyLexiconData.model_validate,
                empty_factory=IdeologyLexiconData,
                entity_name="词库",
                logger=logger,
                count_getter=lambda x: len(x.categories),
                count_label="个一级分类",
            )
            with _store_lock:
                _store = new_data
                _lexicon_source = source
            return _store
    except Exception as e:
        logger.error(f"词库刷新失败: {e}")
        with _store_lock:
            return _store  # 失败时返回当前词库，不中断服务
