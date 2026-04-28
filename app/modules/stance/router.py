import asyncio
from fastapi import APIRouter

from app.core.config import settings
from app.core.exceptions import RequestTimeoutException
from app.infra.llm.metrics import track_service_call
from app.models.schemas import StanceCheckRequest, StanceCheckResponse
from app.modules.stance import usecase

router = APIRouter(prefix="/ideology-stance", tags=["ideology-stance"])


@router.post("/check", response_model=StanceCheckResponse)
@track_service_call("stance_check")
async def check_stance(body: StanceCheckRequest) -> StanceCheckResponse:
    timeout = settings.timeouts.stance_timeout_seconds or settings.timeouts.request_timeout_seconds
    try:
        return await asyncio.wait_for(usecase.run_stance_check(body), timeout=timeout)
    except asyncio.TimeoutError:
        raise RequestTimeoutException("立场检测请求超时，请减少输入数据量或稍后重试")
