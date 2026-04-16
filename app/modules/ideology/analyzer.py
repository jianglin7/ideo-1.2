import asyncio
import logging
from app.core.exceptions import ServiceUnavailableException
from app.models.schemas import Slice, SliceAnalysis
from app.modules.ideology import repository as lexicon_filter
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
    path = settings.prompt_path
    if path.exists():
        return path.read_text(encoding="utf-8")
    return "你是一个思政融入度分析助手，请分析以下课堂文本是否包含思政内容。"


def _build_matched_context(matched: list[lexicon_filter.MatchedKeyword]) -> str:
    """构建命中关键词的上下文，带三级结构。"""
    lines = [f"- {m.keyword}（{m.level1} > {m.level2}）" for m in matched]
    return "检测到以下思政关键词：\n" + "\n".join(lines)


async def _analyze_slice(sl: Slice) -> SliceAnalysis:
    # 关键词粗筛：未命中词库则跳过 LLM 调用
    matched = lexicon_filter.filter_slice(sl.text)
    if not matched:
        return SliceAnalysis(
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

    # 命中关键词，构建上下文并调用 LLM 精分析
    matched_context = _build_matched_context(matched)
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
        return SliceAnalysis(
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
        return SliceAnalysis(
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

    return SliceAnalysis(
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


async def analyze_slices(slices: list[Slice]) -> list[SliceAnalysis]:
    batch_size = settings.llm_max_concurrency
    results = []

    for i in range(0, len(slices), batch_size):
        batch = slices[i:i + batch_size]
        tasks = [_analyze_slice(sl) for sl in batch]
        batch_results = await asyncio.gather(*tasks)
        results.extend(batch_results)

    return results
