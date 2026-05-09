import asyncio
from fastapi import APIRouter

from app.core.config import settings
from app.core.exceptions import RequestTimeoutException
from app.infra.llm.metrics import track_service_call
from app.models.schemas import (
    IdeologyEvalRequest,
    IdeologyEvalResponse,
    KeywordsModifyRequest,
    IdeologyLexiconData,
    IdeologyLexiconReplaceRequest,
    IdeologyDimensionUpsertRequest,
)
from app.modules.ideology_eval import usecase

router = APIRouter(prefix="/ideology-eval", tags=["ideology-eval"])


@router.post("/run", response_model=IdeologyEvalResponse)
@track_service_call("ideology_eval")
async def run_analysis(body: IdeologyEvalRequest) -> IdeologyEvalResponse:
    timeout = settings.timeouts.ideology_eval_timeout_seconds or settings.timeouts.request_timeout_seconds
    try:
        return await asyncio.wait_for(usecase.run_analysis(body), timeout=timeout)
    except asyncio.TimeoutError:
        raise RequestTimeoutException("思政分析请求超时，请减少输入数据量或稍后重试")


@router.get("/metrics")
async def get_metrics() -> dict:
    return usecase.get_metrics()


@router.get("/circuit-breaker")
async def get_circuit_breaker_status() -> dict:
    return usecase.get_circuit_breaker_status()


@router.post("/reload-config")
async def reload_config() -> dict:
    return usecase.reload_config()


@router.get("/lexicon", response_model=IdeologyLexiconData)
def get_lexicon() -> IdeologyLexiconData:
    return usecase.get_lexicon()


@router.put("/lexicon", response_model=IdeologyLexiconData)
def replace_lexicon(body: IdeologyLexiconReplaceRequest) -> IdeologyLexiconData:
    return usecase.replace_lexicon(body)


@router.post("/lexicon/webhook/reload", response_model=IdeologyLexiconData)
def webhook_reload_lexicon() -> IdeologyLexiconData:
    return usecase.webhook_reload_lexicon()


@router.post("/lexicon/categories/{l1_name}", response_model=IdeologyLexiconData)
def add_category(l1_name: str) -> IdeologyLexiconData:
    return usecase.add_category(l1_name)


@router.delete("/lexicon/categories/{l1_name}", response_model=IdeologyLexiconData)
def delete_category(l1_name: str) -> IdeologyLexiconData:
    return usecase.delete_category(l1_name)


@router.post("/lexicon/categories/{l1_name}/children", response_model=IdeologyLexiconData)
def upsert_level2(l1_name: str, body: IdeologyDimensionUpsertRequest) -> IdeologyLexiconData:
    return usecase.upsert_level2(l1_name, body)


@router.delete("/lexicon/categories/{l1_name}/children/{l2_name}", response_model=IdeologyLexiconData)
def delete_level2(l1_name: str, l2_name: str) -> IdeologyLexiconData:
    return usecase.delete_level2(l1_name, l2_name)


@router.post("/lexicon/categories/{l1_name}/children/{l2_name}/keywords", response_model=IdeologyLexiconData)
def add_keywords(l1_name: str, l2_name: str, body: KeywordsModifyRequest) -> IdeologyLexiconData:
    return usecase.add_keywords(l1_name, l2_name, body)


@router.delete("/lexicon/categories/{l1_name}/children/{l2_name}/keywords", response_model=IdeologyLexiconData)
def delete_keywords(l1_name: str, l2_name: str, body: KeywordsModifyRequest) -> IdeologyLexiconData:
    return usecase.delete_keywords(l1_name, l2_name, body)
