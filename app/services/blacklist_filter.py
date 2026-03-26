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
            return data
        except Exception as e:
            logger.warning("黑名单远端加载失败（%s），降级读本地种子文件：%s", url, e)

    path = Path(__file__).parent.parent / "data" / "blacklist.json"
    if not path.exists():
        logger.warning("本地黑名单文件不存在：%s，黑名单为空", path)
        return BlacklistData()
    data = BlacklistData.model_validate(json.loads(path.read_text(encoding="utf-8")))
    logger.info("黑名单从本地种子文件加载：%s，共 %d 个实体库", path, len(data.categories))
    return data


_store: BlacklistData = _load_seed()


def filter_slices(slices: list) -> list[BlacklistHit]:
    """检测切片中的黑名单关键词，返回命中记录（去重）"""
    hits = []
    with _store_lock:
        for sl in slices:
            # 记录已命中的关键词，避免重复
            matched_keywords = set()
            for cat in _store.categories:
                for keyword in cat.keywords:
                    if keyword in sl.text and keyword not in matched_keywords:
                        matched_keywords.add(keyword)
                        hits.append(BlacklistHit(
                            category=cat.name,
                            keyword=keyword,
                            start_time=sl.start_time,
                            end_time=sl.end_time,
                            text=sl.text
                        ))
    return hits


def get_data() -> BlacklistData:
    with _store_lock:
        return _store


def reload_from_source() -> BlacklistData:
    """从远端或本地重新加载黑名单"""
    global _store
    try:
        new_data = _load_seed()
        with _store_lock:
            _store = new_data
        return _store
    except Exception as e:
        logger.error(f"黑名单刷新失败: {e}")
        with _store_lock:
            return _store
