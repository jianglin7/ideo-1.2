import json
import logging
import httpx
import threading
from typing import NamedTuple
from pathlib import Path
from app.models.schemas import LexiconData, LexiconLevel1, LexiconLevel2
from app.core.config import settings

logger = logging.getLogger(__name__)

# ── 内存存储，启动时从 Java 端或种子文件加载 ──────────────────────────────────

_store_lock = threading.RLock()
_lexicon_source = "未知"  # 记录词库来源


def _load_seed() -> LexiconData:
    global _lexicon_source
    url = settings.lexicon_source_url
    if url:
        try:
            resp = httpx.get(url, timeout=10.0)
            resp.raise_for_status()
            data = LexiconData.model_validate(resp.json())
            _lexicon_source = f"远程: {url}"
            logger.info("词库从远端加载成功：%s，共 %d 个一级分类", url, len(data.categories))

            # 持久化到本地
            try:
                local_path = settings.lexicon_seed_path
                local_path.parent.mkdir(parents=True, exist_ok=True)
                local_path.write_text(
                    json.dumps(data.model_dump(), ensure_ascii=False, indent=2),
                    encoding="utf-8"
                )
                logger.info(f"词库已保存到本地: {local_path}")
            except Exception as e:
                logger.warning(f"词库保存到本地失败: {e}")

            return data
        except Exception as e:
            logger.warning("词库远端加载失败（%s: %s），降级读本地种子文件", url, e)

    path: Path = settings.lexicon_seed_path
    if not path.exists():
        _lexicon_source = "空"
        logger.warning("本地种子文件不存在：%s，词库为空", path)
        return LexiconData()

    try:
        content = path.read_text(encoding="utf-8")
        json_data = json.loads(content)
        data = LexiconData.model_validate(json_data)
        _lexicon_source = f"本地: {path}"
        logger.info("词库从本地种子文件加载：%s，共 %d 个一级分类", path, len(data.categories))
        return data
    except json.JSONDecodeError as e:
        _lexicon_source = "空"
        logger.error("词库 JSON 格式错误：%s (行 %d, 列 %d)，词库为空", e.msg, e.lineno, e.colno)
        return LexiconData()
    except Exception as e:
        _lexicon_source = "空"
        logger.error("词库加载失败：%s，词库为空", e)
        return LexiconData()


_store: LexiconData = _load_seed()


class MatchedKeyword(NamedTuple):
    keyword: str
    level1: str
    level2: str


def _flatten(data: LexiconData) -> list[MatchedKeyword]:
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

def _persist_to_local():
    """持久化当前词库到本地文件"""
    try:
        local_path = settings.lexicon_seed_path
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_text(
            json.dumps(_store.model_dump(), ensure_ascii=False, indent=2),
            encoding="utf-8"
        )
        logger.info(f"词库已持久化到本地: {local_path}")
    except Exception as e:
        logger.error(f"词库持久化失败: {e}")


def get_data() -> LexiconData:
    with _store_lock:
        return _store


def add_category(name: str) -> LexiconData:
    with _store_lock:
        if not any(l1.name == name for l1 in _store.categories):
            _store.categories.append(LexiconLevel1(name=name))
        _persist_to_local()
        return _store


def delete_category(l1_name: str) -> LexiconData:
    with _store_lock:
        _store.categories = [l1 for l1 in _store.categories if l1.name != l1_name]
        _persist_to_local()
        return _store


def upsert_level2(l1_name: str, l2_name: str, keywords: list[str]) -> LexiconData:
    with _store_lock:
        for l1 in _store.categories:
            if l1.name == l1_name:
                for l2 in l1.children:
                    if l2.name == l2_name:
                        l2.keywords = list(dict.fromkeys(l2.keywords + keywords))
                        _persist_to_local()
                        return _store
                l1.children.append(LexiconLevel2(name=l2_name, keywords=keywords))
                _persist_to_local()
                return _store
        raise KeyError(f"一级分类 '{l1_name}' 不存在")


def delete_level2(l1_name: str, l2_name: str) -> LexiconData:
    with _store_lock:
        for l1 in _store.categories:
            if l1.name == l1_name:
                l1.children = [l2 for l2 in l1.children if l2.name != l2_name]
                _persist_to_local()
                return _store
        raise KeyError(f"一级分类 '{l1_name}' 不存在")


def add_keywords(l1_name: str, l2_name: str, keywords: list[str]) -> LexiconData:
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


def delete_keywords(l1_name: str, l2_name: str, keywords: list[str]) -> LexiconData:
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


def replace_all(categories: list[LexiconLevel1]) -> LexiconData:
    with _store_lock:
        _store.categories = categories
        _persist_to_local()
        return _store


def reload_from_source() -> LexiconData:
    """从远端或本地重新加载词库，用于 Webhook 触发刷新。"""
    global _store, _lexicon_source
    try:
        # 尝试从远程加载
        url = settings.lexicon_source_url
        if url:
            resp = httpx.get(url, timeout=10.0)
            resp.raise_for_status()
            new_data = LexiconData.model_validate(resp.json())

            # 更新内存
            with _store_lock:
                _store = new_data
                _lexicon_source = f"远程: {url}"

            # 持久化到本地
            local_path = settings.lexicon_seed_path
            local_path.write_text(
                json.dumps(new_data.model_dump(), ensure_ascii=False, indent=2),
                encoding="utf-8"
            )
            logger.info(f"词库已从远程加载并保存到本地: {local_path}")
            return _store
        else:
            # 无远程 URL，从本地重新加载
            new_data = _load_seed()
            with _store_lock:
                _store = new_data
            return _store
    except Exception as e:
        logger.error(f"词库刷新失败: {e}")
        with _store_lock:
            return _store  # 失败时返回当前词库，不中断服务
