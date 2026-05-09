from app.core.config import reload_settings, settings
from app.core.exceptions import (
    BadRequestException,
    CircuitBreakerOpenException,
    NotFoundException,
    ServiceUnavailableException,
)
from app.infra.llm import client as llm_client
from app.infra.llm.circuit_breaker import circuit_breaker
from app.infra.llm.metrics import metrics
from app.middleware.request_id import get_request_id
from app.models.schemas import (
    IdeologyEvalRequest,
    IdeologyEvalResponse,
    KeywordsModifyRequest,
    IdeologyLexiconData,
    IdeologyLexiconReplaceRequest,
    IdeologyDimensionUpsertRequest,
    IdeologyScoringConfig,
    IdeologySliceResult,
)
from app.modules.ideology_eval import analyzer, repository as lexicon_filter, scorer
from app.modules.sensitive import repository as sensitive_filter
from app.shared import slicing


def _merge_ideology_seconds(results: list[IdeologySliceResult]) -> float:
    intervals = sorted(
        [(float(s.start_time), float(s.end_time)) for s in results if s.has_ideology]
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


async def run_analysis(body: IdeologyEvalRequest) -> IdeologyEvalResponse:
    llm_client.reset_usage()
    request_id = get_request_id()

    if not body.segments:
        raise BadRequestException("segments 不能为空")
    if len(body.segments) > settings.business_limits.max_segments:
        raise BadRequestException(f"segments 数量不能超过 {settings.business_limits.max_segments}")
    if body.window_seconds <= 0:
        raise BadRequestException("window_seconds 必须大于 0")
    if body.window_seconds > settings.business_limits.max_window_seconds:
        raise BadRequestException(f"window_seconds 不能超过 {settings.business_limits.max_window_seconds}")

    for i, seg in enumerate(body.segments):
        if not seg.text or not seg.text.strip():
            raise BadRequestException(f"segment[{i}] 文本不能为空")
        if len(seg.text) > settings.business_limits.max_segment_text_length_short:
            raise BadRequestException(
                f"segment[{i}] 文本长度 {len(seg.text)} 超过限制 {settings.business_limits.max_segment_text_length_short}"
            )
        try:
            start = float(seg.start_time)
            end = float(seg.end_time)
            if start < 0 or end < 0:
                raise BadRequestException(f"segment[{i}] 时间不能为负数")
            if start >= end:
                raise BadRequestException(f"segment[{i}] start_time 必须小于 end_time")
        except (ValueError, TypeError):
            raise BadRequestException(f"segment[{i}] 时间格式错误，必须为数字")

    if circuit_breaker.is_open:
        raise CircuitBreakerOpenException("LLM 服务暂时不可用，请稍后重试")

    cfg = body.scoring or IdeologyScoringConfig()
    slices = slicing.slice_segments(body.segments, body.window_seconds)
    emb_cfg = body.embedding
    results = await analyzer.analyze_slices(
        slices,
        use_embedding=bool(emb_cfg and emb_cfg.enabled),
        embedding_top_k=emb_cfg.top_k if emb_cfg else None,
        embedding_threshold=emb_cfg.threshold if emb_cfg else None,
    )

    total_seconds = (
        max(float(seg.end_time) for seg in body.segments) - min(float(seg.start_time) for seg in body.segments)
        if body.segments
        else 0.0
    )
    ideology_seconds = _merge_ideology_seconds(results)
    score = scorer.compute_score(results, total_seconds, cfg)
    usage = llm_client.get_usage()

    return IdeologyEvalResponse(
        total_seconds=f"{total_seconds:.2f}",
        ideology_seconds=f"{ideology_seconds:.2f}",
        ideology_slices=[s for s in results if s.has_ideology],
        score=score,
        usage=usage,
        request_id=request_id,
    )


def get_metrics() -> dict:
    return metrics.get_stats()


def get_circuit_breaker_status() -> dict:
    return circuit_breaker.get_status()


def reload_config() -> dict:
    try:
        reload_settings()
        metrics.reconfigure(settings.metrics_max_records)
        analyzer.reset_runtime_state()
        sensitive_filter.reset_runtime_state()
        return {"status": "ok", "message": "配置已重新加载"}
    except Exception as e:
        raise ServiceUnavailableException(f"配置重载失败: {str(e)}")


def get_lexicon() -> IdeologyLexiconData:
    return lexicon_filter.get_data()


def replace_lexicon(body: IdeologyLexiconReplaceRequest) -> IdeologyLexiconData:
    return lexicon_filter.replace_all(body.categories)


def webhook_reload_lexicon() -> IdeologyLexiconData:
    return lexicon_filter.reload_from_source()


def add_category(l1_name: str) -> IdeologyLexiconData:
    return lexicon_filter.add_category(l1_name)


def delete_category(l1_name: str) -> IdeologyLexiconData:
    return lexicon_filter.delete_category(l1_name)


def upsert_level2(l1_name: str, body: IdeologyDimensionUpsertRequest) -> IdeologyLexiconData:
    try:
        return lexicon_filter.upsert_level2(l1_name, body.name, body.keywords)
    except KeyError as e:
        raise NotFoundException(detail=str(e))


def delete_level2(l1_name: str, l2_name: str) -> IdeologyLexiconData:
    try:
        return lexicon_filter.delete_level2(l1_name, l2_name)
    except KeyError as e:
        raise NotFoundException(detail=str(e))


def add_keywords(l1_name: str, l2_name: str, body: KeywordsModifyRequest) -> IdeologyLexiconData:
    try:
        return lexicon_filter.add_keywords(l1_name, l2_name, body.keywords)
    except KeyError as e:
        raise NotFoundException(detail=str(e))


def delete_keywords(l1_name: str, l2_name: str, body: KeywordsModifyRequest) -> IdeologyLexiconData:
    try:
        return lexicon_filter.delete_keywords(l1_name, l2_name, body.keywords)
    except KeyError as e:
        raise NotFoundException(detail=str(e))
