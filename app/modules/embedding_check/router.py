from fastapi import APIRouter

from app.modules.embedding_check.schemas import (
    EmbeddingCheckRequest,
    EmbeddingCheckResponse,
    EmbeddingRebuildResponse,
    EmbeddingStatusResponse,
)
from app.modules.embedding_check import usecase

router = APIRouter(prefix="/embedding-check", tags=["embedding-check"])


@router.post("/ideology-lexicon", response_model=EmbeddingCheckResponse)
async def check_ideology_lexicon(body: EmbeddingCheckRequest) -> EmbeddingCheckResponse:
    return await usecase.check_ideology_lexicon(body)


@router.post("/ideology-lexicon/rebuild", response_model=EmbeddingRebuildResponse)
async def rebuild_ideology_lexicon_index() -> EmbeddingRebuildResponse:
    return await usecase.rebuild_ideology_lexicon_index()


@router.get("/ideology-lexicon/status", response_model=EmbeddingStatusResponse)
def get_ideology_lexicon_index_status() -> EmbeddingStatusResponse:
    return usecase.get_ideology_lexicon_index_status()


@router.post("/reload-env")
def reload_embedding_env() -> dict:
    """从项目根 .env 重新加载本模块配置（不重建 FAISS）。"""
    from app.modules.embedding_check.config import reload_embedding_check_settings

    reload_embedding_check_settings()
    return {"status": "ok", "message": "embedding_check 配置已重新加载"}
