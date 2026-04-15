import asyncio
from fastapi import APIRouter
from app.models.schemas import StanceCheckRequest, StanceCheckResponse, StanceSegmentResult
from app.modules.stance import usecase as stance_checker
from app.infra.llm import client as llm_client
from app.infra.llm.metrics import track_service_call
from app.core.exceptions import BadRequestException

router = APIRouter(prefix="/v1/ideology-stance", tags=["ideology-stance"])

# 文本长度限制（字符数）
MAX_SEGMENTS = 10000
MAX_TEXT_LENGTH = 10000


@router.post("/check", response_model=StanceCheckResponse)
@track_service_call("stance_check")
async def check_stance(body: StanceCheckRequest) -> StanceCheckResponse:
    """立场研判接口：每个片段对应一个规则进行检测"""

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

    # 对每个 segment 进行验证和立场研判
    tasks = []
    for i, seg in enumerate(body.segments):
        if not seg.text.strip():
            raise BadRequestException(f"segment[{i}] 文本不能为空")
        if len(seg.text) > MAX_TEXT_LENGTH:
            raise BadRequestException(f"segment[{i}] 文本长度不能超过 {MAX_TEXT_LENGTH} 字符")
        if not seg.rule.name.strip():
            raise BadRequestException(f"segment[{i}] 规则名称不能为空")
        if not seg.rule.definition.strip():
            raise BadRequestException(f"segment[{i}] 规则释义不能为空")
        try:
            start = float(seg.start_time)
            end = float(seg.end_time)
            if start < 0 or end < 0:
                raise BadRequestException(f"segment[{i}] 时间不能为负数")
            if start >= end:
                raise BadRequestException(f"segment[{i}] start_time 必须小于 end_time")
        except (ValueError, TypeError):
            raise BadRequestException(f"segment[{i}] 时间格式错误")

        tasks.append(stance_checker.check_stance(seg.text, seg.rule, body.sensitivity))

    # 批量执行,避免一次性创建过多并发任务
    BATCH_SIZE = 50
    results = []
    for i in range(0, len(tasks), BATCH_SIZE):
        batch = tasks[i:i + BATCH_SIZE]
        batch_results = await asyncio.gather(*batch)
        results.extend(batch_results)

    # 构建响应
    segment_results = [
        StanceSegmentResult(
            start_time=str(seg.start_time),
            end_time=str(seg.end_time),
            text=seg.text,
            rule_name=result.rule_name,
            is_violation=result.is_violation,
            confidence=result.confidence,
            evidence=result.evidence
        )
        for seg, result in zip(body.segments, results)
    ]

    # 获取累计的 usage
    usage = llm_client.get_usage()

    return StanceCheckResponse(results=segment_results, usage=usage, request_id=request_id)
