import asyncio
from fastapi import APIRouter

from app.core.config import settings
from app.core.exceptions import RequestTimeoutException
from app.infra.llm.metrics import track_service_call
from app.models.schemas import (
    ASRInput,
    AnalysisReport,
    KeywordsModifyRequest,
    LexiconData,
    LexiconReplaceRequest,
    Level2UpsertRequest,
)
from app.modules.ideology import usecase

router = APIRouter(prefix="/ideology-analysis", tags=["ideology-analysis"])


@router.post("/run", response_model=AnalysisReport)
@track_service_call("ideology_analysis")
async def run_analysis(body: ASRInput) -> AnalysisReport:
    timeout = settings.timeouts.ideology_timeout_seconds or settings.timeouts.request_timeout_seconds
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


@router.get("/lexicon", response_model=LexiconData)
def get_lexicon() -> LexiconData:
    return usecase.get_lexicon()


@router.put("/lexicon", response_model=LexiconData)
def replace_lexicon(body: LexiconReplaceRequest) -> LexiconData:
    return usecase.replace_lexicon(body)


@router.post("/lexicon/webhook/reload", response_model=LexiconData)
def webhook_reload_lexicon() -> LexiconData:
    return usecase.webhook_reload_lexicon()


@router.post("/lexicon/categories/{l1_name}", response_model=LexiconData)
def add_category(l1_name: str) -> LexiconData:
    return usecase.add_category(l1_name)


@router.delete("/lexicon/categories/{l1_name}", response_model=LexiconData)
def delete_category(l1_name: str) -> LexiconData:
    return usecase.delete_category(l1_name)


@router.post("/lexicon/categories/{l1_name}/children", response_model=LexiconData)
def upsert_level2(l1_name: str, body: Level2UpsertRequest) -> LexiconData:
    return usecase.upsert_level2(l1_name, body)


@router.delete("/lexicon/categories/{l1_name}/children/{l2_name}", response_model=LexiconData)
def delete_level2(l1_name: str, l2_name: str) -> LexiconData:
    return usecase.delete_level2(l1_name, l2_name)


@router.post("/lexicon/categories/{l1_name}/children/{l2_name}/keywords", response_model=LexiconData)
def add_keywords(l1_name: str, l2_name: str, body: KeywordsModifyRequest) -> LexiconData:
    return usecase.add_keywords(l1_name, l2_name, body)


@router.delete("/lexicon/categories/{l1_name}/children/{l2_name}/keywords", response_model=LexiconData)
def delete_keywords(l1_name: str, l2_name: str, body: KeywordsModifyRequest) -> LexiconData:
    return usecase.delete_keywords(l1_name, l2_name, body)
