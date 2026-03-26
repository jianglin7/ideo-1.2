import asyncio
from fastapi import APIRouter
from app.models.schemas import StanceCheckRequest, StanceCheckResponse
from app.services import stance_checker

router = APIRouter(prefix="/v1/stance", tags=["stance"])


@router.post("/check", response_model=StanceCheckResponse)
async def check_stance(body: StanceCheckRequest) -> StanceCheckResponse:
    """立场研判接口：基于大模型语义分析判断文本是否违反指定规则"""

    # 并发检测所有规则
    tasks = [
        stance_checker.check_stance(body.text, rule, body.sensitivity)
        for rule in body.rules
    ]
    results = await asyncio.gather(*tasks)

    return StanceCheckResponse(
        text=body.text,
        start_time=body.start_time,
        end_time=body.end_time,
        results=list(results)
    )
