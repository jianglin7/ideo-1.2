import logging
import threading

from app.core.config import settings
from app.models.schemas import BlacklistCategory, BlacklistData, BlacklistHit
from app.shared.repository_io import fetch_remote_model, load_local_model, persist_model_to_local

logger = logging.getLogger(__name__)

_store_lock = threading.RLock()


def _load_seed() -> BlacklistData:
    """从远端或本地加载黑名单"""
    url = settings.blacklist_source_url
    if url:
        try:
            data = fetch_remote_model(
                url=url,
                model_validate=BlacklistData.model_validate,
                entity_name="黑名单",
                logger=logger,
                count_getter=lambda x: len(x.categories),
                count_label="个实体库",
            )
            persist_model_to_local(
                data=data,
                local_path=settings.blacklist_seed_path,
                entity_name="黑名单",
                logger=logger,
                success_verb="保存",
            )
            return data
        except Exception as e:
            logger.warning("黑名单远端加载失败（%s），降级读本地种子文件：%s", url, e)

    data, _ = load_local_model(
        local_path=settings.blacklist_seed_path,
        model_validate=BlacklistData.model_validate,
        empty_factory=BlacklistData,
        entity_name="黑名单",
        logger=logger,
        count_getter=lambda x: len(x.categories),
        count_label="个实体库",
    )
    return data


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
        url = settings.blacklist_source_url
        if url:
            new_data = fetch_remote_model(
                url=url,
                model_validate=BlacklistData.model_validate,
                entity_name="黑名单",
                logger=logger,
                count_getter=lambda x: len(x.categories),
                count_label="个实体库",
            )

            # 更新内存并持久化（在锁内完成，保证一致性）
            with _store_lock:
                _store = new_data
                _persist_to_local()

            logger.info("黑名单已从远程加载并保存到本地")
            return _store
        else:
            # 无远程 URL，从本地重新加载
            new_data, _ = load_local_model(
                local_path=settings.blacklist_seed_path,
                model_validate=BlacklistData.model_validate,
                empty_factory=BlacklistData,
                entity_name="黑名单",
                logger=logger,
                count_getter=lambda x: len(x.categories),
                count_label="个实体库",
            )
            with _store_lock:
                _store = new_data
            return _store
    except Exception as e:
        logger.error(f"黑名单刷新失败: {e}")
        with _store_lock:
            return _store


# ── CRUD 管理接口（自动持久化到本地文件）──────────────────────────────────────────────────────────

def _persist_to_local() -> None:
    """持久化当前黑名单到本地文件"""
    persist_model_to_local(
        data=_store,
        local_path=settings.blacklist_seed_path,
        entity_name="黑名单",
        logger=logger,
        success_verb="持久化",
    )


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
