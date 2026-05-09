from app.modules.embedding_check.config import settings
from app.modules.embedding_check import repository
from app.modules.embedding_check.schemas import (
    EmbeddingCheckRequest,
    EmbeddingCheckResponse,
    EmbeddingRebuildResponse,
    EmbeddingSegmentMatch,
    EmbeddingStatusResponse,
)


async def check_ideology_lexicon(body: EmbeddingCheckRequest) -> EmbeddingCheckResponse:
    top_k = body.top_k or settings.embedding_default_top_k
    threshold = body.threshold if body.threshold is not None else settings.embedding_default_threshold

    matches: list[EmbeddingSegmentMatch] = []

    if body.text and body.text.strip():
        items = await repository.search_text(body.text, top_k=top_k, threshold=threshold)
        matches.append(EmbeddingSegmentMatch(text=body.text, items=items))

    for seg in body.segments or []:
        items = await repository.search_text(seg.text, top_k=top_k, threshold=threshold)
        matches.append(
            EmbeddingSegmentMatch(
                text=seg.text,
                start_time=str(seg.start_time),
                end_time=str(seg.end_time),
                items=items,
            )
        )

    return EmbeddingCheckResponse(
        embedding_model=settings.embedding_model,
        threshold=threshold,
        top_k=top_k,
        matches=matches,
    )


async def rebuild_ideology_lexicon_index() -> EmbeddingRebuildResponse:
    data = await repository.rebuild_index()
    return EmbeddingRebuildResponse(**data)


def get_ideology_lexicon_index_status() -> EmbeddingStatusResponse:
    data = repository.get_status()
    return EmbeddingStatusResponse(**data)
