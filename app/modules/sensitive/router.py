from fastapi import APIRouter

from app.infra.llm.metrics import track_service_call
from app.models.schemas import SensitiveCheckRequest, SensitiveCheckResponse, SensitiveData
from app.modules.sensitive import usecase

router = APIRouter(prefix="/v1/sensitive", tags=["sensitive"])


@router.get("", response_model=SensitiveData)
def get_sensitive() -> SensitiveData:
    return usecase.get_sensitive()


@router.post("/webhook/reload", response_model=SensitiveData)
def webhook_reload() -> SensitiveData:
    return usecase.webhook_reload()


@router.post("/check", response_model=SensitiveCheckResponse)
@track_service_call("sensitive_check")
async def check_sensitive(body: SensitiveCheckRequest) -> SensitiveCheckResponse:
    return await usecase.check_sensitive(body)
