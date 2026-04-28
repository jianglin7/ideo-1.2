from app.core.config import settings
from app.core.exceptions import BadRequestException, NotFoundException
from app.middleware.request_id import get_request_id
from app.models.schemas import BlacklistCheckRequest, BlacklistCheckResponse, BlacklistData, KeywordsModifyRequest
from app.modules.blacklist import repository as blacklist_filter
from app.shared import slicing


def get_blacklist() -> BlacklistData:
    return blacklist_filter.get_data()


def webhook_reload() -> BlacklistData:
    return blacklist_filter.reload_from_source()


def check_blacklist(body: BlacklistCheckRequest) -> BlacklistCheckResponse:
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
            raise BadRequestException(f"segment[{i}] 时间格式错误")

    slices = slicing.slice_segments(body.segments, body.window_seconds)
    hits = blacklist_filter.filter_slices(slices)
    return BlacklistCheckResponse(hits=hits, request_id=request_id)


def add_category(category_name: str) -> BlacklistData:
    return blacklist_filter.add_category(category_name)


def delete_category(category_name: str) -> BlacklistData:
    return blacklist_filter.delete_category(category_name)


def add_keywords(category_name: str, body: KeywordsModifyRequest) -> BlacklistData:
    try:
        return blacklist_filter.add_keywords(category_name, body.keywords)
    except KeyError as e:
        raise NotFoundException(detail=str(e))


def delete_keywords(category_name: str, body: KeywordsModifyRequest) -> BlacklistData:
    try:
        return blacklist_filter.delete_keywords(category_name, body.keywords)
    except KeyError as e:
        raise NotFoundException(detail=str(e))
