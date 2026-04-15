from fastapi import APIRouter
from app.models.schemas import SensitiveCheckRequest, SensitiveCheckResponse, SensitiveData
from app.modules.sensitive import repository as sensitive_filter
from app.infra.llm.metrics import track_service_call
from app.infra.llm.client import reset_usage, get_usage
from app.models.schemas import UsageInfo
from app.core.exceptions import BadRequestException

router = APIRouter(prefix="/v1/sensitive", tags=["sensitive"])

MAX_SEGMENTS = 10000
MAX_SEGMENT_TEXT_LENGTH = 5000


@router.get("", response_model=SensitiveData)
def get_sensitive() -> SensitiveData:
    """获取完整敏感词库"""
    return sensitive_filter.get_data()


@router.post("/webhook/reload", response_model=SensitiveData)
def webhook_reload() -> SensitiveData:
    """重新加载敏感词库"""
    return sensitive_filter.reload_from_source()


@router.post("/check", response_model=SensitiveCheckResponse)
@track_service_call("sensitive_check")
async def check_sensitive(body: SensitiveCheckRequest) -> SensitiveCheckResponse:
    """敏感词检测接口"""
    from app.middleware.request_id import get_request_id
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
    return SensitiveCheckResponse(
        hits=hits,
        request_id=request_id,
        usage=UsageInfo(**usage_dict)
    )
