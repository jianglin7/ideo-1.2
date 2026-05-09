import asyncio
import logging
from app.core.exceptions import ServiceUnavailableException
from app.models.schemas import Slice, IdeologySliceResult
from app.modules.ideology_eval import repository as lexicon_filter
from app.infra.llm import client as llm_client
from app.core.config import settings

logger = logging.getLogger(__name__)

_semaphore: asyncio.Semaphore | None = None
_semaphore_limit: int | None = None


def _get_semaphore() -> asyncio.Semaphore:
    global _semaphore, _semaphore_limit
    current_limit = settings.llm_max_concurrency
    if _semaphore is None or _semaphore_limit != current_limit:
        _semaphore = asyncio.Semaphore(current_limit)
        _semaphore_limit = current_limit
    return _semaphore


def reset_runtime_state() -> None:
    """重置运行时缓存，使热重载后的配置立即生效。"""
    global _semaphore, _semaphore_limit
    _semaphore = None
    _semaphore_limit = None


def _load_ideology_prompt() -> str:
    """加载思政分析提示词"""
    path = settings.ideology_eval_prompt_path
    if path.exists():
        return path.read_text(encoding="utf-8")
    return "你是一个思政融入度分析助手，请分析以下课堂文本是否包含思政内容。"


def _build_matched_context(
    matched: list[lexicon_filter.MatchedKeyword],
    source: str = "keyword",
) -> str:
    """构建命中关键词的上下文，带三级结构。

    source = "keyword"：精确关键词命中（关键词在文本中出现）。
    source = "embedding"：语义召回（关键词不一定在文本中出现，仅语义相近）。
    """
    lines = [f"- {m.keyword}（{m.level1} > {m.level2}）" for m in matched]
    if source == "embedding":
        header = "通过语义召回得到以下相关思政概念（关键词不一定原文出现，请结合文本语义判断）："
    else:
        header = "检测到以下思政关键词："
    return header + "\n" + "\n".join(lines)


async def _embedding_recall(
    text: str,
    top_k: int | None = None,
    threshold: float | None = None,
) -> list[lexicon_filter.MatchedKeyword]:
    """每个切片做 embedding 召回；失败时返回空列表，不抛错。"""
    try:
        from app.modules.embedding_check import repository as emb_repo
        from app.modules.embedding_check.config import settings as emb_settings

        top_k = top_k if top_k is not None else emb_settings.embedding_default_top_k
        threshold = threshold if threshold is not None else emb_settings.embedding_default_threshold
        items = await emb_repo.search_text(text, top_k=top_k, threshold=threshold)
    except Exception as e:
        preview = text if len(text) <= 80 else text[:80] + "…"
        logger.warning("[embedding] 召回失败，跳过 LLM | text=%r | err=%s", preview, e)
        return []

    return [
        lexicon_filter.MatchedKeyword(
            keyword=it["keyword"],
            level1=it["level1"],
            level2=it["level2"],
        )
        for it in items
    ]


async def _analyze_slice(
    sl: Slice,
    use_embedding: bool = False,
    embedding_top_k: int | None = None,
    embedding_threshold: float | None = None,
) -> IdeologySliceResult:
    # use_embedding=true：每个切片直接走 embedding 语义召回；
    # use_embedding=false：维持精确关键词匹配。
    if use_embedding:
        matched = await _embedding_recall(
            sl.text,
            top_k=embedding_top_k,
            threshold=embedding_threshold,
        )
        matched_source = "embedding"
    else:
        matched = lexicon_filter.filter_slice(sl.text)
        matched_source = "keyword"

    # 未命中则跳过 LLM
    if not matched:
        return IdeologySliceResult(
            start_time=str(sl.start_time),
            end_time=str(sl.end_time),
            text=sl.text,
            has_ideology=False,
            dimensions=[],
            naturalness="低",
            summary="",
            evidence="未检测到思政相关关键词",
            highlights=[],
        )

    # 命中后调用 LLM 精分析
    matched_context = _build_matched_context(matched, source=matched_source)
    system_prompt = _load_ideology_prompt()

    try:
        async with _get_semaphore():
            result = await llm_client.call_llm(
                user_message=sl.text,
                system_prompt=system_prompt,
                context=matched_context
            )
    except ServiceUnavailableException as e:
        logger.warning(f"LLM 暂时不可用，切片降级处理: {e.message}")
        return IdeologySliceResult(
            start_time=str(sl.start_time),
            end_time=str(sl.end_time),
            text=sl.text,
            has_ideology=False,
            dimensions=[],
            naturalness="低",
            summary="",
            evidence=f"LLM 暂时不可用: {e.message}",
            highlights=[],
        )
    except ValueError as e:
        logger.error(f"LLM 调用参数错误: {e}")
        raise
    except Exception:
        logger.exception("LLM 调用出现未知错误")
        raise

    # 验证返回结果类型
    if not isinstance(result, dict):
        logger.error(f"LLM 返回非字典类型: {type(result)}")
        return IdeologySliceResult(
            start_time=str(sl.start_time),
            end_time=str(sl.end_time),
            text=sl.text,
            has_ideology=False,
            dimensions=[],
            naturalness="低",
            summary="",
            evidence="LLM 返回格式错误",
            highlights=[],
        )

    has_ideology = bool(result.get("has_ideology", False))

    naturalness = result.get("naturalness", "低")
    if not isinstance(naturalness, str) or naturalness not in ("高", "中", "低"):
        naturalness = "低"

    # 从匹配的关键词中提取二级分类（去重）
    dimensions = list({m.level2 for m in matched}) if has_ideology else []

    highlights = result.get("highlights", []) if has_ideology else []
    if not isinstance(highlights, list):
        highlights = []

    summary = result.get("summary", "")
    if not isinstance(summary, str):
        summary = ""

    evidence = result.get("evidence", "")
    if not isinstance(evidence, str):
        evidence = ""

    return IdeologySliceResult(
        start_time=str(sl.start_time),
        end_time=str(sl.end_time),
        text=sl.text,
        has_ideology=has_ideology,
        dimensions=dimensions,
        naturalness=naturalness,
        summary=summary,
        evidence=evidence,
        highlights=highlights,
    )


async def analyze_slices(
    slices: list[Slice],
    use_embedding: bool = False,
    embedding_top_k: int | None = None,
    embedding_threshold: float | None = None,
) -> list[IdeologySliceResult]:
    batch_size = settings.llm_max_concurrency
    results = []

    for i in range(0, len(slices), batch_size):
        batch = slices[i:i + batch_size]
        tasks = [
            _analyze_slice(
                sl,
                use_embedding=use_embedding,
                embedding_top_k=embedding_top_k,
                embedding_threshold=embedding_threshold,
            )
            for sl in batch
        ]
        batch_results = await asyncio.gather(*tasks)
        results.extend(batch_results)

    return results
