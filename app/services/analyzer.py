import asyncio
from app.models.schemas import Slice, SliceAnalysis
from app.services import lexicon_filter, llm_client
from app.core.config import settings

_semaphore: asyncio.Semaphore | None = None


def _get_semaphore() -> asyncio.Semaphore:
    global _semaphore
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(settings.llm_max_concurrency)
    return _semaphore


async def _analyze_slice(sl: Slice, lexicon_context: str) -> SliceAnalysis:
    async with _get_semaphore():
        result = await llm_client.call_llm(sl.text, lexicon_context)

    has_ideology = bool(result.get("has_ideology", False))

    naturalness = result.get("naturalness", "低")
    if naturalness not in ("高", "中", "低"):
        naturalness = "低"

    dimensions = result.get("dimensions", []) if has_ideology else []
    if not isinstance(dimensions, list):
        dimensions = []

    highlights = result.get("highlights", []) if has_ideology else []
    if not isinstance(highlights, list):
        highlights = []

    return SliceAnalysis(
        window_start=sl.window_start,
        window_end=sl.window_end,
        text=sl.text,
        has_ideology=has_ideology,
        dimensions=dimensions,
        naturalness=naturalness,
        summary=result.get("summary", ""),
        evidence=result.get("evidence", ""),
        highlights=highlights,
    )


async def analyze_slices(slices: list[Slice]) -> list[SliceAnalysis]:
    lexicon_context = lexicon_filter.build_lexicon_context()
    batch_size = settings.llm_max_concurrency
    results = []

    for i in range(0, len(slices), batch_size):
        batch = slices[i:i + batch_size]
        tasks = [_analyze_slice(sl, lexicon_context) for sl in batch]
        batch_results = await asyncio.gather(*tasks)
        results.extend(batch_results)

    return results
