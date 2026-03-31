import asyncio
from fastapi import APIRouter
from app.models.schemas import StanceCheckRequest, StanceCheckResponse, StanceSegmentResult
from app.services import stance_checker
from app.core.exceptions import BadRequestException

router = APIRouter(prefix="/v1/ideology-stance", tags=["ideology-stance"])

# 文本长度限制（字符数）
MAX_TEXT_LENGTH = 10000


@router.post("/check", response_model=StanceCheckResponse)
async def check_stance(body: StanceCheckRequest) -> StanceCheckResponse:
    """立场研判接口：每个片段对应一个规则进行检测"""

    # 参数验证
    if not body.segments:
        raise BadRequestException("segments 不能为空")

    # 对每个 segment 进行立场研判（一对一）
    tasks = []
    for seg in body.segments:
        if len(seg.text) > MAX_TEXT_LENGTH:
            raise BadRequestException(f"segment 文本长度不能超过 {MAX_TEXT_LENGTH} 字符")

        tasks.append(stance_checker.check_stance(seg.text, seg.rule, body.sensitivity))

    results = await asyncio.gather(*tasks)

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

    return StanceCheckResponse(results=segment_results)
