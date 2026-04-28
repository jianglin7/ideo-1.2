import asyncio
from fastapi import APIRouter

from app.core.config import settings
from app.core.exceptions import RequestTimeoutException
from app.infra.llm.metrics import track_service_call
from app.models.schemas import SensitiveCheckRequest, SensitiveCheckResponse, SensitiveData
from app.modules.sensitive import usecase

router = APIRouter(prefix="/sensitive", tags=["sensitive"])


@router.get("", response_model=SensitiveData)
def get_sensitive() -> SensitiveData:
    return usecase.get_sensitive()


@router.post("/webhook/reload", response_model=SensitiveData)
def webhook_reload() -> SensitiveData:
    return usecase.webhook_reload()


@router.post("/check", response_model=SensitiveCheckResponse)
@track_service_call("sensitive_check")
async def check_sensitive(body: SensitiveCheckRequest) -> SensitiveCheckResponse:
    timeout = settings.timeouts.sensitive_timeout_seconds or settings.timeouts.request_timeout_seconds
    try:
        return await asyncio.wait_for(usecase.check_sensitive(body), timeout=timeout)
    except asyncio.TimeoutError:
        raise RequestTimeoutException("敏感词检测请求超时，请减少输入数据量或稍后重试")
