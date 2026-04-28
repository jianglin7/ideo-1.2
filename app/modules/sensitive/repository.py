import logging
import asyncio
import threading
from app.core.config import settings
from app.models.schemas import SensitiveData, SensitiveHit
from app.shared.repository_io import fetch_remote_model, load_local_model, persist_model_to_local

logger = logging.getLogger(__name__)

_FALLBACK_PROMPT = "你是内容安全审核专家。判断文本中的敏感词是否真正敏感。返回 JSON: {\"is_sensitive\": true/false, \"reason\": \"说明\"}"

_llm_semaphore: asyncio.Semaphore | None = None
_semaphore_limit: int | None = None

def _get_semaphore() -> asyncio.Semaphore:
    global _llm_semaphore, _semaphore_limit
    current_limit = settings.llm_max_concurrency
    if _llm_semaphore is None or _semaphore_limit != current_limit:
        _llm_semaphore = asyncio.Semaphore(current_limit)
        _semaphore_limit = current_limit
    return _llm_semaphore

def _get_system_prompt() -> str:
    """每次调用从文件读取，支持热更新"""
    try:
        return settings.sensitive_prompt_path.read_text(encoding="utf-8")
    except Exception as e:
        logger.error("敏感词提示词加载失败: %s", e)
        return _FALLBACK_PROMPT

_store_lock = threading.RLock()


def _load_seed() -> SensitiveData:
    url = settings.sensitive_source_url
    if url:
        try:
            data = fetch_remote_model(
                url=url,
                model_validate=SensitiveData.model_validate,
                entity_name="敏感词库",
                logger=logger,
                count_getter=lambda x: len(x.categories),
                count_label="个分类",
            )
            persist_model_to_local(
                data=data,
                local_path=settings.sensitive_seed_path,
                entity_name="敏感词库",
                logger=logger,
                success_verb="保存",
            )
            return data
        except Exception as e:
            logger.warning("敏感词库远端加载失败（%s），降级读本地种子文件：%s", url, e)

    data, _ = load_local_model(
        local_path=settings.sensitive_seed_path,
        model_validate=SensitiveData.model_validate,
        empty_factory=SensitiveData,
        entity_name="敏感词库",
        logger=logger,
        count_getter=lambda x: len(x.categories),
        count_label="个分类",
    )
    return data


_store: SensitiveData = _load_seed()


def _mask_keywords(text: str, keywords: list) -> str:
    """将敏感词替换为 [***] 以避免触发 LLM 安全过滤"""
    result = text
    for kw in keywords:
        keyword_text = kw.keyword if hasattr(kw, 'keyword') else kw["keyword"]
        result = result.replace(keyword_text, "[***]")
    return result


async def _llm_verify_hit(hit: SensitiveHit, context_texts: list[str]) -> SensitiveHit | None:
    """用 LLM 结合上下文语义验证命中是否真正敏感，返回 None 表示误报"""
    from app.infra.llm.client import call_llm
    system_prompt = _get_system_prompt()
    masked_context = "\n".join(_mask_keywords(t, hit.keywords) for t in context_texts)
    masked_text = _mask_keywords(hit.text, hit.keywords)
    user_msg = f"上下文：\n{masked_context}\n\n待审核文本（其中[***]代表被标注的疑似敏感词）：{masked_text}"
    try:
        async with _get_semaphore():
            result = await call_llm(user_msg, system_prompt)
        if "is_sensitive" not in result:
            logger.warning("LLM 二次验证返回缺少 is_sensitive 字段，保留原命中: %s", result)
            return hit
        is_sensitive = result["is_sensitive"]
        if isinstance(is_sensitive, str):
            is_sensitive = is_sensitive.lower() not in ("false", "0", "no")
        if not is_sensitive:
            return None
    except Exception as e:
        logger.warning("敏感词 LLM 二次验证失败，保留原命中: %s", e)
    return hit


async def filter_slices_with_secondary_check(segments: list) -> list[SensitiveHit]:
    """关键词匹配后，对每个命中进行 LLM 语义二次验证"""
    hits = filter_slices(segments)
    if not hits:
        return hits

    # 建立 hit.text -> segment 索引映射
    text_to_indices = {}
    for idx, seg in enumerate(segments):
        if seg.text not in text_to_indices:
            text_to_indices[seg.text] = []
        text_to_indices[seg.text].append(idx)

    text_list = [seg.text for seg in segments]

    def get_context(hit_text: str) -> list[str]:
        indices = text_to_indices.get(hit_text, [])
        if not indices:
            # 未找到匹配，取前 5 条作为有限上下文，避免发送全量文本
            return text_list[:5]
        seg_idx = indices[0]
        start = max(0, seg_idx - 2)
        end = min(len(text_list), seg_idx + 3)
        return text_list[start:end]

    # 分批处理，避免一次性创建过多协程
    batch_size = max(1, settings.batch.sensitive_secondary_batch_size)
    filtered_hits = []
    for i in range(0, len(hits), batch_size):
        batch = hits[i:i + batch_size]
        tasks = [_llm_verify_hit(hit, get_context(hit.text)) for hit in batch]
        results = await asyncio.gather(*tasks)
        filtered_hits.extend(h for h in results if h is not None)

    if len(filtered_hits) < len(hits):
        logger.info("敏感词二次验证：%d 个命中中 %d 个被过滤（误报）", len(hits), len(hits) - len(filtered_hits))
    return filtered_hits


def filter_slices(segments: list) -> list[SensitiveHit]:
    hits = []
    with _store_lock:
        for seg in segments:
            matched_keywords = []
            seen = set()
            for cat in _store.categories:
                for keyword in cat.keywords:
                    if keyword not in seen and keyword in seg.text:
                        seen.add(keyword)
                        matched_keywords.append({"category": cat.name, "keyword": keyword})
            if matched_keywords:
                hits.append(SensitiveHit(
                    start_time=str(seg.start_time),
                    end_time=str(seg.end_time),
                    text=seg.text,
                    keywords=matched_keywords
                ))
    return hits


def get_data() -> SensitiveData:
    with _store_lock:
        return _store


def reload_from_source() -> SensitiveData:
    global _store
    new_data = _load_seed()
    with _store_lock:
        _store = new_data
    return _store


def reset_runtime_state() -> None:
    """重置运行时缓存，使热重载后的配置立即生效。"""
    global _llm_semaphore, _semaphore_limit
    _llm_semaphore = None
    _semaphore_limit = None
