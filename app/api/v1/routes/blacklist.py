from fastapi import APIRouter
from app.models.schemas import BlacklistData, BlacklistCategory
from app.services import blacklist_filter

router = APIRouter(prefix="/v1/blacklist", tags=["blacklist"])


@router.get("", response_model=BlacklistData)
def get_blacklist() -> BlacklistData:
    """获取完整黑名单"""
    return blacklist_filter.get_data()


@router.post("/webhook/reload", response_model=BlacklistData)
def webhook_reload() -> BlacklistData:
    """Webhook 接口：远端黑名单更新时调用此接口刷新本地缓存"""
    return blacklist_filter.reload_from_source()
