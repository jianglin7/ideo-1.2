import json
import logging
import httpx
import threading
from pathlib import Path
from app.models.schemas import BlacklistData, BlacklistCategory, ASRSegment, BlacklistHit
from app.core.config import settings

logger = logging.getLogger(__name__)

_store_lock = threading.RLock()


def _load_seed() -> BlacklistData:
    """从远端或本地加载黑名单"""
    url = getattr(settings, 'blacklist_source_url', '')
    if url:
        try:
            resp = httpx.get(url, timeout=10.0)
            resp.raise_for_status()
            data = BlacklistData.model_validate(resp.json())
            logger.info("黑名单从远端加载成功：%s，共 %d 个实体库", url, len(data.categories))

            # 持久化到本地
            try:
                local_path = Path(__file__).parent.parent / "data" / "blacklist.json"
                local_path.parent.mkdir(parents=True, exist_ok=True)
                local_path.write_text(
                    json.dumps(data.model_dump(), ensure_ascii=False, indent=2),
                    encoding="utf-8"
                )
                logger.info(f"黑名单已保存到本地: {local_path}")
            except Exception as e:
                logger.warning(f"黑名单保存到本地失败: {e}")

            return data
        except Exception as e:
            logger.warning("黑名单远端加载失败（%s），降级读本地种子文件：%s", url, e)

    path = Path(__file__).parent.parent / "data" / "blacklist.json"
    if not path.exists():
        logger.warning("本地黑名单文件不存在：%s，黑名单为空", path)
        return BlacklistData()

    try:
        content = path.read_text(encoding="utf-8")
        json_data = json.loads(content)
        data = BlacklistData.model_validate(json_data)
        logger.info("黑名单从本地种子文件加载：%s，共 %d 个实体库", path, len(data.categories))
        return data
    except json.JSONDecodeError as e:
        logger.error("黑名单 JSON 格式错误：%s (行 %d, 列 %d)，黑名单为空", e.msg, e.lineno, e.colno)
        return BlacklistData()
    except Exception as e:
        logger.error("黑名单加载失败：%s，黑名单为空", e)
        return BlacklistData()


_store: BlacklistData = _load_seed()


def filter_slices(slices: list) -> list[BlacklistHit]:
    """检测切片中的黑名单关键词，按切片聚合返回"""
    hits = []
    with _store_lock:
        for sl in slices:
            matched_keywords = []
            seen = set()

            for cat in _store.categories:
                for keyword in cat.keywords:
                    if keyword in sl.text and keyword not in seen:
                        seen.add(keyword)
                        matched_keywords.append({
                            "category": cat.name,
                            "keyword": keyword
                        })

            # 只有命中关键词的切片才记录
            if matched_keywords:
                hits.append(BlacklistHit(
                    start_time=str(sl.start_time),
                    end_time=str(sl.end_time),
                    text=sl.text,
                    keywords=matched_keywords
                ))
    return hits


def get_data() -> BlacklistData:
    with _store_lock:
        return _store


def reload_from_source() -> BlacklistData:
    """从远端或本地重新加载黑名单"""
    global _store
    try:
        # 尝试从远程加载
        url = getattr(settings, 'blacklist_source_url', '')
        if url:
            resp = httpx.get(url, timeout=10.0)
            resp.raise_for_status()
            new_data = BlacklistData.model_validate(resp.json())

            # 更新内存
            with _store_lock:
                _store = new_data

            # 持久化到本地
            local_path = Path(__file__).parent.parent / "data" / "blacklist.json"
            local_path.write_text(
                json.dumps(new_data.model_dump(), ensure_ascii=False, indent=2),
                encoding="utf-8"
            )
            logger.info(f"黑名单已从远程加载并保存到本地: {local_path}")
            return _store
        else:
            # 无远程 URL，从本地重新加载
            new_data = _load_seed()
            with _store_lock:
                _store = new_data
            return _store
    except Exception as e:
        logger.error(f"黑名单刷新失败: {e}")
        with _store_lock:
            return _store


# ── CRUD 管理接口（自动持久化到本地文件）──────────────────────────────────────────────────────────

def _persist_to_local():
    """持久化当前黑名单到本地文件"""
    try:
        local_path = Path(__file__).parent.parent / "data" / "blacklist.json"
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_text(
            json.dumps(_store.model_dump(), ensure_ascii=False, indent=2),
            encoding="utf-8"
        )
        logger.info(f"黑名单已持久化到本地: {local_path}")
    except Exception as e:
        logger.error(f"黑名单持久化失败: {e}")


def add_category(name: str) -> BlacklistData:
    """添加分类"""
    with _store_lock:
        if not any(cat.name == name for cat in _store.categories):
            _store.categories.append(BlacklistCategory(name=name, keywords=[]))
        _persist_to_local()
        return _store


def delete_category(name: str) -> BlacklistData:
    """删除分类"""
    with _store_lock:
        _store.categories = [cat for cat in _store.categories if cat.name != name]
        _persist_to_local()
        return _store


def add_keywords(category_name: str, keywords: list[str]) -> BlacklistData:
    """添加关键词到指定分类"""
    with _store_lock:
        for cat in _store.categories:
            if cat.name == category_name:
                cat.keywords = list(dict.fromkeys(cat.keywords + keywords))
                _persist_to_local()
                return _store
        raise KeyError(f"分类 '{category_name}' 不存在")


def delete_keywords(category_name: str, keywords: list[str]) -> BlacklistData:
    """从指定分类删除关键词"""
    with _store_lock:
        for cat in _store.categories:
            if cat.name == category_name:
                cat.keywords = [kw for kw in cat.keywords if kw not in keywords]
                _persist_to_local()
                return _store
        raise KeyError(f"分类 '{category_name}' 不存在")
