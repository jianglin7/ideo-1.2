import logging
from fastapi import APIRouter
from app.models.schemas import ValueJudgmentRequest, ValueJudgmentResponse, ValueJudgmentRequestObject, TextSegment
from app.modules.value_judgment.pipeline import run_value_judgment_pipeline
from app.infra.llm.metrics import track_service_call
from app.infra.llm import client as llm_client
from app.core.exceptions import BadRequestException
from app.core.config import settings

router = APIRouter(prefix="/v1/value-judgment", tags=["value-judgment"])

logger = logging.getLogger(__name__)

# 输入限制
MAX_SEGMENTS = 10000
MAX_TEXT_LENGTH = 10000
MAX_WINDOW_SECONDS = 600


@router.post("/check", response_model=ValueJudgmentResponse)
@track_service_call("value_judgment")
async def check_value_judgment(body: ValueJudgmentRequest) -> ValueJudgmentResponse:
    """价值观判断接口"""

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
    if body.window_seconds > MAX_WINDOW_SECONDS:
        raise BadRequestException(f"window_seconds 不能超过 {MAX_WINDOW_SECONDS}")

    # 验证每个 segment
    for i, seg in enumerate(body.segments):
        if not seg.text.strip():
            raise BadRequestException(f"segment[{i}] 文本不能为空")
        if len(seg.text) > MAX_TEXT_LENGTH:
            raise BadRequestException(
                f"segment[{i}] 文本长度 {len(seg.text)} 超过限制 {MAX_TEXT_LENGTH}"
            )
        try:
            start = float(seg.start_time)
            end = float(seg.end_time)
            if start < 0 or end < 0:
                raise BadRequestException(f"segment[{i}] 时间不能为负数")
            if start >= end:
                raise BadRequestException(f"segment[{i}] start_time 必须小于 end_time")
        except (ValueError, TypeError):
            raise BadRequestException(f"segment[{i}] 时间格式错误")

    # 转换为内部格式
    text_segments = [
        TextSegment(text=seg.text, start_time=seg.start_time, end_time=seg.end_time)
        for seg in body.segments
    ]

    req_obj = ValueJudgmentRequestObject(
        course_name=body.course_name,
        textSegments=text_segments,
        window_seconds=body.window_seconds
    )

    # 执行价值观判断
    result, usage = await run_value_judgment_pipeline(req_obj)

    return ValueJudgmentResponse(
        model=settings.llm_model,
        result=result,
        usage=usage,
        request_id=request_id
    )
