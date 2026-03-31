import logging
from fastapi import APIRouter
from app.models.schemas import ValueJudgmentRequest, ValueJudgmentResponse
from app.models.entities import ValueJudgmentRequestObject, TextSegment
from app.services.value_judgment import run_value_judgment_pipeline
from app.core.exceptions import BadRequestException
from app.core.config import settings

router = APIRouter(prefix="/v1/value-judgment", tags=["value-judgment"])

logger = logging.getLogger(__name__)

# 输入限制
MAX_SEGMENTS = 10000
MAX_TEXT_LENGTH = 10000


@router.post("/check", response_model=ValueJudgmentResponse)
async def check_value_judgment(body: ValueJudgmentRequest) -> ValueJudgmentResponse:
    """价值观判断接口"""

    # 参数验证
    if not body.segments:
        raise BadRequestException("segments 不能为空")
    if len(body.segments) > MAX_SEGMENTS:
        raise BadRequestException(f"segments 数量不能超过 {MAX_SEGMENTS}")

    # 验证文本长度
    for i, seg in enumerate(body.segments):
        if len(seg.text) > MAX_TEXT_LENGTH:
            raise BadRequestException(
                f"segment[{i}] 文本长度 {len(seg.text)} 超过限制 {MAX_TEXT_LENGTH}"
            )

    # 转换为内部格式
    text_segments = [
        TextSegment(text=seg.text, start_time=seg.start_time, end_time=seg.end_time)
        for seg in body.segments
    ]

    req_obj = ValueJudgmentRequestObject(
        course_name=body.course_name,
        textSegments=text_segments
    )

    # 执行价值观判断
    result, usage = await run_value_judgment_pipeline(req_obj)

    return ValueJudgmentResponse(
        model=settings.llm_model,
        result=result,
        usage=usage
    )
