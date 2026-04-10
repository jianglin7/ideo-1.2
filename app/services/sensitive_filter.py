import json
import logging
import asyncio
import threading
import re
from app.core.config import settings
from app.models.schemas import BlacklistData, BlacklistHit

logger = logging.getLogger(__name__)

_PROMPT_PATH = settings.sensitive_prompt_path
_system_prompt: str | None = None

_llm_semaphore: asyncio.Semaphore | None = None

def _get_semaphore() -> asyncio.Semaphore:
    global _llm_semaphore
    if _llm_semaphore is None:
        from app.core.config import settings
        _llm_semaphore = asyncio.Semaphore(settings.llm_max_concurrency)
    return _llm_semaphore

def _get_system_prompt() -> str:
    global _system_prompt
    if _system_prompt is None:
        try:
            _system_prompt = _PROMPT_PATH.read_text(encoding="utf-8")
        except Exception as e:
            logger.error("敏感词提示词加载失败: %s", e)
            _system_prompt = "你是内容安全审核专家。判断文本中的敏感词是否真正敏感。返回 JSON: {\"is_sensitive\": true/false, \"reason\": \"说明\"}"
    return _system_prompt

_store_lock = threading.RLock()
_LOCAL_PATH = settings.sensitive_seed_path


def _load_seed() -> BlacklistData:
    if not _LOCAL_PATH.exists():
        logger.warning("本地敏感词文件不存在：%s，敏感词库为空", _LOCAL_PATH)
        return BlacklistData()
    try:
        data = BlacklistData.model_validate(json.loads(_LOCAL_PATH.read_text(encoding="utf-8")))
        logger.info("敏感词库从本地加载：%s，共 %d 个分类", _LOCAL_PATH, len(data.categories))
        return data
    except Exception as e:
        logger.error("敏感词库加载失败：%s，敏感词库为空", e)
        return BlacklistData()


_store: BlacklistData = _load_seed()


async def _llm_verify_hit(hit: BlacklistHit, context_texts: list[str]) -> BlacklistHit | None:
    """用 LLM 结合上下文语义验证命中是否真正敏感，返回 None 表示误报"""
    from app.services.llm_client import call_llm
    system_prompt = _get_system_prompt()
    keywords = [kw.keyword for kw in hit.keywords]
    context = "\n".join(context_texts)
    user_msg = f"上下文：\n{context}\n\n待审核文本：{hit.text}\n命中敏感词：{', '.join(keywords)}"
    try:
        async with _get_semaphore():
            result = await call_llm(user_msg, system_prompt)
        if not result.get("is_sensitive", True):
            return None
    except Exception as e:
        logger.warning("敏感词 LLM 二次验证失败，保留原命中: %s", e)
    return hit


async def filter_slices_with_secondary_check(segments: list) -> list[BlacklistHit]:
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
            return text_list
        seg_idx = indices[0]  # 取第一个匹配
        start = max(0, seg_idx - 2)
        end = min(len(text_list), seg_idx + 3)
        return text_list[start:end]

    tasks = [_llm_verify_hit(hit, get_context(hit.text)) for hit in hits]
    results = await asyncio.gather(*tasks)
    filtered_hits = [h for h in results if h is not None]
    if len(filtered_hits) < len(hits):
        logger.info("敏感词二次验证：%d 个命中中 %d 个被过滤（误报）", len(hits), len(hits) - len(filtered_hits))
    return filtered_hits


def filter_slices(segments: list) -> list[BlacklistHit]:
    hits = []
    with _store_lock:
        for seg in segments:
            matched_keywords = []
            seen = set()
            for cat in _store.categories:
                for keyword in cat.keywords:
                    if keyword not in seen:
                        pattern = r'\b' + re.escape(keyword) + r'\b'
                        if re.search(pattern, seg.text):
                            seen.add(keyword)
                            matched_keywords.append({"category": cat.name, "keyword": keyword})
            if matched_keywords:
                hits.append(BlacklistHit(
                    start_time=str(seg.start_time),
                    end_time=str(seg.end_time),
                    text=seg.text,
                    keywords=matched_keywords
                ))
    return hits


def get_data() -> BlacklistData:
    with _store_lock:
        return _store


def reload_from_source() -> BlacklistData:
    global _store
    new_data = _load_seed()
    with _store_lock:
        _store = new_data
    return _store
