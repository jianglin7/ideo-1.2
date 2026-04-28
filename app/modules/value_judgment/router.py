import asyncio
from fastapi import APIRouter

from app.core.config import settings
from app.core.exceptions import RequestTimeoutException
from app.infra.llm.metrics import track_service_call
from app.models.schemas import ValueJudgmentRequest, ValueJudgmentResponse
from app.modules.value_judgment import usecase

router = APIRouter(prefix="/value-judgment", tags=["value-judgment"])


@router.post("/check", response_model=ValueJudgmentResponse)
@track_service_call("value_judgment")
async def check_value_judgment(body: ValueJudgmentRequest) -> ValueJudgmentResponse:
    timeout = settings.timeouts.value_judgment_timeout_seconds or settings.timeouts.request_timeout_seconds
    try:
        return await asyncio.wait_for(usecase.run_value_judgment_check(body), timeout=timeout)
    except asyncio.TimeoutError:
        raise RequestTimeoutException("价值判断请求超时，请减少输入数据量或稍后重试")
