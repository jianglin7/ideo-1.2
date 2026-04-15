from app.core.exceptions import BadRequestException
from app.infra.llm.client import get_usage, reset_usage
from app.middleware.request_id import get_request_id
from app.models.schemas import SensitiveCheckRequest, SensitiveCheckResponse, SensitiveData, UsageInfo
from app.modules.sensitive import repository as sensitive_filter

MAX_SEGMENTS = 10000
MAX_SEGMENT_TEXT_LENGTH = 5000


def get_sensitive() -> SensitiveData:
    return sensitive_filter.get_data()


def webhook_reload() -> SensitiveData:
    return sensitive_filter.reload_from_source()


async def check_sensitive(body: SensitiveCheckRequest) -> SensitiveCheckResponse:
    request_id = get_request_id()

    if not body.segments:
        raise BadRequestException("segments 不能为空")
    if len(body.segments) > MAX_SEGMENTS:
        raise BadRequestException(f"segments 数量不能超过 {MAX_SEGMENTS}")

    for i, seg in enumerate(body.segments):
        if not seg.text.strip():
            raise BadRequestException(f"segment[{i}] 文本不能为空")
        if len(seg.text) > MAX_SEGMENT_TEXT_LENGTH:
            raise BadRequestException(f"segment[{i}] 文本长度 {len(seg.text)} 超过限制 {MAX_SEGMENT_TEXT_LENGTH}")

    reset_usage()
    if body.secondary_check:
        hits = await sensitive_filter.filter_slices_with_secondary_check(body.segments)
    else:
        hits = sensitive_filter.filter_slices(body.segments)

    usage_dict = get_usage()
    return SensitiveCheckResponse(hits=hits, request_id=request_id, usage=UsageInfo(**usage_dict))
