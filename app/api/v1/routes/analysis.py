from fastapi import APIRouter
from app.models.schemas import ASRInput, AnalysisReport, ScoringConfig, SliceAnalysis
from app.services import slicer, analyzer, scorer, blacklist_filter
from app.services.metrics import metrics
from app.services.circuit_breaker import circuit_breaker
from app.core.config import reload_settings

router = APIRouter(prefix="/v1/analysis", tags=["analysis"])


def _merge_ideology_seconds(results: list[SliceAnalysis]) -> float:
    """合并重叠的思政时间窗口，返回实际覆盖的不重叠时长。"""
    intervals = sorted(
        [(s.start_time, s.end_time) for s in results if s.has_ideology]
    )
    if not intervals:
        return 0.0
    cur_start, cur_end = intervals[0]
    total = 0.0
    for start, end in intervals[1:]:
        if start <= cur_end:
            cur_end = max(cur_end, end)
        else:
            total += cur_end - cur_start
            cur_start, cur_end = start, end
    total += cur_end - cur_start
    return total


@router.post("/run", response_model=AnalysisReport)
async def run_analysis(body: ASRInput) -> AnalysisReport:
    cfg = body.scoring or ScoringConfig()

    # 黑名单检测
    blacklist_hits = blacklist_filter.filter_segments(body.segments)

    # 思政分析
    slices = slicer.slice_segments(body.segments, body.window_seconds)
    results = await analyzer.analyze_slices(slices)

    # 计算总时长：使用所有 segment 的实际时间范围
    if body.segments:
        total_seconds = max(seg.end_time for seg in body.segments) - min(seg.start_time for seg in body.segments)
    else:
        total_seconds = 0.0

    ideology_seconds = _merge_ideology_seconds(results)
    score = scorer.compute_score(results, total_seconds, cfg)
    return AnalysisReport(
        course_id=body.course_id,
        total_seconds=total_seconds,
        ideology_seconds=ideology_seconds,
        ideology_slices=[s for s in results if s.has_ideology],
        score=score,
        blacklist_hits=blacklist_hits,
    )


@router.get("/metrics")
async def get_metrics() -> dict:
    return metrics.get_stats()


@router.get("/circuit-breaker")
async def get_circuit_breaker_status() -> dict:
    return circuit_breaker.get_status()


@router.post("/reload-config")
async def reload_config() -> dict:
    reload_settings()
    return {"status": "ok", "message": "配置已重新加载"}
