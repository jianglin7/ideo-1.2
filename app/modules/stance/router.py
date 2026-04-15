from fastapi import APIRouter

from app.infra.llm.metrics import track_service_call
from app.models.schemas import StanceCheckRequest, StanceCheckResponse
from app.modules.stance import usecase

router = APIRouter(prefix="/v1/ideology-stance", tags=["ideology-stance"])


@router.post("/check", response_model=StanceCheckResponse)
@track_service_call("stance_check")
async def check_stance(body: StanceCheckRequest) -> StanceCheckResponse:
    return await usecase.run_stance_check(body)
