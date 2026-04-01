from fastapi import APIRouter
from app.models.schemas import (
    ASRInput, AnalysisReport, ScoringConfig, SliceAnalysis,
    LexiconData, Level2UpsertRequest, KeywordsModifyRequest, LexiconReplaceRequest
)
from app.services import slicer, analyzer, scorer, lexicon_filter
from app.services.metrics import metrics, track_service_call
from app.services.circuit_breaker import circuit_breaker
from app.services import llm_client
from app.core.config import reload_settings
from app.core.exceptions import BadRequestException, ServiceUnavailableException, NotFoundException

router = APIRouter(prefix="/v1/ideology-analysis", tags=["ideology-analysis"])

# 输入限制
MAX_SEGMENTS = 10000  # 最大 segment 数量
MAX_SEGMENT_TEXT_LENGTH = 5000  # 单个 segment 最大字符数
MAX_WINDOW_SECONDS = 600  # 最大窗口时长（秒）


def _merge_ideology_seconds(results: list[SliceAnalysis]) -> float:
    """合并重叠的思政时间窗口，返回实际覆盖的不重叠时长。"""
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


@router.post("/run", response_model=AnalysisReport)
@track_service_call("ideology_analysis")
async def run_analysis(body: ASRInput) -> AnalysisReport:
    # 重置 usage 计数器
    llm_client.reset_usage()

    # 获取 request_id
    from app.middleware.request_id import get_request_id
    request_id = get_request_id()

    # 参数验证
    if not body.segments:
        raise BadRequestException("segments 不能为空")
    if len(body.segments) > MAX_SEGMENTS:
        raise BadRequestException(f"segments 数量不能超过 {MAX_SEGMENTS}")
    if body.window_seconds <= 0:
        raise BadRequestException("window_seconds 必须大于 0")
    if body.window_seconds > MAX_WINDOW_SECONDS:
        raise BadRequestException(f"window_seconds 不能超过 {MAX_WINDOW_SECONDS}")

    # 验证每个 segment
    for i, seg in enumerate(body.segments):
        if not seg.text or not seg.text.strip():
            raise BadRequestException(f"segment[{i}] 文本不能为空")
        if len(seg.text) > MAX_SEGMENT_TEXT_LENGTH:
            raise BadRequestException(
                f"segment[{i}] 文本长度 {len(seg.text)} 超过限制 {MAX_SEGMENT_TEXT_LENGTH}"
            )
        # 验证时间格式和有效性
        try:
            start = float(seg.start_time)
            end = float(seg.end_time)
            if start < 0 or end < 0:
                raise BadRequestException(f"segment[{i}] 时间不能为负数")
            if start >= end:
                raise BadRequestException(f"segment[{i}] start_time 必须小于 end_time")
        except (ValueError, TypeError):
            raise BadRequestException(f"segment[{i}] 时间格式错误，必须为数字")

    # 检查熔断器状态
    if circuit_breaker.is_open:
        raise ServiceUnavailableException("LLM 服务暂时不可用，请稍后重试")

    cfg = body.scoring or ScoringConfig()

    # 思政分析
    slices = slicer.slice_segments(body.segments, body.window_seconds)
    results = await analyzer.analyze_slices(slices)

    # 计算总时长：使用所有 segment 的实际时间范围
    if body.segments:
        total_seconds = max(float(seg.end_time) for seg in body.segments) - min(float(seg.start_time) for seg in body.segments)
    else:
        total_seconds = 0.0

    ideology_seconds = _merge_ideology_seconds(results)
    score = scorer.compute_score(results, total_seconds, cfg)

    # 获取累计的 usage
    usage = llm_client.get_usage()

    return AnalysisReport(
        total_seconds=f"{total_seconds:.2f}",
        ideology_seconds=f"{ideology_seconds:.2f}",
        ideology_slices=[s for s in results if s.has_ideology],
        score=score,
        usage=usage,
        request_id=request_id
    )


@router.get("/metrics")
async def get_metrics() -> dict:
    return metrics.get_stats()


@router.get("/circuit-breaker")
async def get_circuit_breaker_status() -> dict:
    return circuit_breaker.get_status()


@router.post("/reload-config")
async def reload_config() -> dict:
    """热重载配置（需谨慎使用）"""
    try:
        reload_settings()
        return {"status": "ok", "message": "配置已重新加载"}
    except Exception as e:
        raise ServiceUnavailableException(f"配置重载失败: {str(e)}")


# ── 词库管理接口 ──────────────────────────────────────────────────────────

def _raise_not_found(e: KeyError) -> None:
    raise NotFoundException(detail=str(e))


@router.get("/lexicon", response_model=LexiconData)
def get_lexicon() -> LexiconData:
    """获取思政词库"""
    return lexicon_filter.get_data()


@router.put("/lexicon", response_model=LexiconData)
def replace_lexicon(body: LexiconReplaceRequest) -> LexiconData:
    """替换整个词库"""
    return lexicon_filter.replace_all(body.categories)


@router.post("/lexicon/webhook/reload", response_model=LexiconData)
def webhook_reload_lexicon() -> LexiconData:
    """Webhook 接口：远端词库更新时调用此接口刷新本地缓存"""
    return lexicon_filter.reload_from_source()


@router.post("/lexicon/categories/{l1_name}", response_model=LexiconData)
def add_category(l1_name: str) -> LexiconData:
    """添加一级分类"""
    return lexicon_filter.add_category(l1_name)


@router.delete("/lexicon/categories/{l1_name}", response_model=LexiconData)
def delete_category(l1_name: str) -> LexiconData:
    """删除一级分类"""
    return lexicon_filter.delete_category(l1_name)


@router.post("/lexicon/categories/{l1_name}/children", response_model=LexiconData)
def upsert_level2(l1_name: str, body: Level2UpsertRequest) -> LexiconData:
    """添加或更新二级分类"""
    try:
        return lexicon_filter.upsert_level2(l1_name, body.name, body.keywords)
    except KeyError as e:
        _raise_not_found(e)


@router.delete("/lexicon/categories/{l1_name}/children/{l2_name}", response_model=LexiconData)
def delete_level2(l1_name: str, l2_name: str) -> LexiconData:
    """删除二级分类"""
    try:
        return lexicon_filter.delete_level2(l1_name, l2_name)
    except KeyError as e:
        _raise_not_found(e)


@router.post("/lexicon/categories/{l1_name}/children/{l2_name}/keywords", response_model=LexiconData)
def add_keywords(l1_name: str, l2_name: str, body: KeywordsModifyRequest) -> LexiconData:
    """添加关键词"""
    try:
        return lexicon_filter.add_keywords(l1_name, l2_name, body.keywords)
    except KeyError as e:
        _raise_not_found(e)


@router.delete("/lexicon/categories/{l1_name}/children/{l2_name}/keywords", response_model=LexiconData)
def delete_keywords(l1_name: str, l2_name: str, body: KeywordsModifyRequest) -> LexiconData:
    """删除关键词"""
    try:
        return lexicon_filter.delete_keywords(l1_name, l2_name, body.keywords)
    except KeyError as e:
        _raise_not_found(e)
