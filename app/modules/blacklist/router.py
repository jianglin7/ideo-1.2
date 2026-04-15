from fastapi import APIRouter
from app.models.schemas import (
    BlacklistData,
    BlacklistCheckRequest,
    BlacklistCheckResponse,
    KeywordsModifyRequest
)
from app.modules.blacklist import repository as blacklist_filter
from app.modules.ideology import slicer
from app.infra.llm.metrics import track_service_call
from app.core.exceptions import BadRequestException, NotFoundException

router = APIRouter(prefix="/v1/blacklist", tags=["blacklist"])

# 输入限制
MAX_SEGMENTS = 10000
MAX_SEGMENT_TEXT_LENGTH = 5000
MAX_WINDOW_SECONDS = 600


@router.get("", response_model=BlacklistData)
def get_blacklist() -> BlacklistData:
    """获取完整黑名单"""
    return blacklist_filter.get_data()


@router.post("/webhook/reload", response_model=BlacklistData)
def webhook_reload() -> BlacklistData:
    """Webhook 接口：远端黑名单更新时调用此接口刷新本地缓存"""
    return blacklist_filter.reload_from_source()


@router.post("/check", response_model=BlacklistCheckResponse)
@track_service_call("blacklist_check")
def check_blacklist(body: BlacklistCheckRequest) -> BlacklistCheckResponse:
    """黑名单检测接口：检测 ASR 片段是否命中黑名单关键词"""

    # 获取 request_id
    from app.middleware.request_id import get_request_id
    request_id = get_request_id()

    if not body.segments:
        raise BadRequestException("segments 不能为空")
    if len(body.segments) > MAX_SEGMENTS:
        raise BadRequestException(f"segments 数量不能超过 {MAX_SEGMENTS}")
    if body.window_seconds > MAX_WINDOW_SECONDS:
        raise BadRequestException(f"window_seconds 不能超过 {MAX_WINDOW_SECONDS}")

    # 验证单个 segment
    for i, seg in enumerate(body.segments):
        if not seg.text.strip():
            raise BadRequestException(f"segment[{i}] 文本不能为空")
        if len(seg.text) > MAX_SEGMENT_TEXT_LENGTH:
            raise BadRequestException(f"segment[{i}] 文本长度 {len(seg.text)} 超过限制 {MAX_SEGMENT_TEXT_LENGTH}")
        try:
            start = float(seg.start_time)
            end = float(seg.end_time)
            if start < 0 or end < 0:
                raise BadRequestException(f"segment[{i}] 时间不能为负数")
            if start >= end:
                raise BadRequestException(f"segment[{i}] start_time 必须小于 end_time")
        except (ValueError, TypeError):
            raise BadRequestException(f"segment[{i}] 时间格式错误")

    # 合并短片段
    slices = slicer.slice_segments(body.segments, body.window_seconds)

    # 执行黑名单检测
    hits = blacklist_filter.filter_slices(slices)

    return BlacklistCheckResponse(hits=hits, request_id=request_id)


# ── CRUD 管理接口 ──────────────────────────────────────────────────────────

@router.post("/categories/{category_name}", response_model=BlacklistData)
def add_category(category_name: str) -> BlacklistData:
    """添加黑名单分类"""
    return blacklist_filter.add_category(category_name)


@router.delete("/categories/{category_name}", response_model=BlacklistData)
def delete_category(category_name: str) -> BlacklistData:
    """删除黑名单分类"""
    return blacklist_filter.delete_category(category_name)


@router.post("/categories/{category_name}/keywords", response_model=BlacklistData)
def add_keywords(category_name: str, body: KeywordsModifyRequest) -> BlacklistData:
    """添加关键词到指定分类"""
    try:
        return blacklist_filter.add_keywords(category_name, body.keywords)
    except KeyError as e:
        raise NotFoundException(detail=str(e))


@router.delete("/categories/{category_name}/keywords", response_model=BlacklistData)
def delete_keywords(category_name: str, body: KeywordsModifyRequest) -> BlacklistData:
    """从指定分类删除关键词"""
    try:
        return blacklist_filter.delete_keywords(category_name, body.keywords)
    except KeyError as e:
        raise NotFoundException(detail=str(e))
