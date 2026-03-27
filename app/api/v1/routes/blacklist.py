from fastapi import APIRouter
from app.models.schemas import (
    BlacklistData,
    BlacklistCheckRequest,
    BlacklistCheckResponse,
    KeywordsModifyRequest
)
from app.services import blacklist_filter, slicer
from app.core.exceptions import BadRequestException, NotFoundException

router = APIRouter(prefix="/v1/blacklist", tags=["blacklist"])


@router.get("", response_model=BlacklistData)
def get_blacklist() -> BlacklistData:
    """获取完整黑名单"""
    return blacklist_filter.get_data()


@router.post("/webhook/reload", response_model=BlacklistData)
def webhook_reload() -> BlacklistData:
    """Webhook 接口：远端黑名单更新时调用此接口刷新本地缓存"""
    return blacklist_filter.reload_from_source()


@router.post("/check", response_model=BlacklistCheckResponse)
def check_blacklist(body: BlacklistCheckRequest) -> BlacklistCheckResponse:
    """黑名单检测接口：检测 ASR 片段是否命中黑名单关键词"""
    if not body.segments:
        raise BadRequestException("segments 不能为空")

    # 合并短片段
    slices = slicer.slice_segments(body.segments, body.window_seconds)

    # 执行黑名单检测
    hits = blacklist_filter.filter_slices(slices)

    return BlacklistCheckResponse(hits=hits)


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
