from app.core.config import settings
from app.core.exceptions import BadRequestException
from app.infra.llm import client as llm_client
from app.middleware.request_id import get_request_id
from app.models.schemas import TextSegment, ValueJudgmentRequest, ValueJudgmentRequestObject, ValueJudgmentResponse
from app.modules.value_judgment.pipeline import run_value_judgment_pipeline


async def run_value_judgment_check(body: ValueJudgmentRequest) -> ValueJudgmentResponse:
    llm_client.reset_usage()
    request_id = get_request_id()

    if not body.segments:
        raise BadRequestException("segments 不能为空")
    if len(body.segments) > settings.business_limits.max_segments:
        raise BadRequestException(f"segments 数量不能超过 {settings.business_limits.max_segments}")
    if body.window_seconds > settings.business_limits.max_window_seconds:
        raise BadRequestException(f"window_seconds 不能超过 {settings.business_limits.max_window_seconds}")

    for i, seg in enumerate(body.segments):
        if not seg.text.strip():
            raise BadRequestException(f"segment[{i}] 文本不能为空")
        if len(seg.text) > settings.business_limits.max_segment_text_length_long:
            raise BadRequestException(
                f"segment[{i}] 文本长度 {len(seg.text)} 超过限制 {settings.business_limits.max_segment_text_length_long}"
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

    req_obj = ValueJudgmentRequestObject(
        course_name=body.course_name,
        textSegments=[TextSegment(text=seg.text, start_time=seg.start_time, end_time=seg.end_time) for seg in body.segments],
        window_seconds=body.window_seconds,
    )

    result, usage = await run_value_judgment_pipeline(req_obj)
    return ValueJudgmentResponse(model=settings.llm_model, result=result, usage=usage, request_id=request_id)
