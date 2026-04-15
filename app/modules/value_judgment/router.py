from fastapi import APIRouter

from app.infra.llm.metrics import track_service_call
from app.models.schemas import ValueJudgmentRequest, ValueJudgmentResponse
from app.modules.value_judgment import usecase

router = APIRouter(prefix="/v1/value-judgment", tags=["value-judgment"])


@router.post("/check", response_model=ValueJudgmentResponse)
@track_service_call("value_judgment")
async def check_value_judgment(body: ValueJudgmentRequest) -> ValueJudgmentResponse:
    return await usecase.run_value_judgment_check(body)
