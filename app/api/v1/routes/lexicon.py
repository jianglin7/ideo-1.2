from fastapi import APIRouter, HTTPException
from app.models.schemas import (
    LexiconData, Level2UpsertRequest, KeywordsModifyRequest, LexiconReplaceRequest,
)
from app.services import lexicon_filter

router = APIRouter(prefix="/v1/lexicon", tags=["lexicon"])


def _raise(e: KeyError) -> None:
    raise HTTPException(status_code=404, detail=str(e))


@router.get("", response_model=LexiconData)
def get_lexicon() -> LexiconData:
    return lexicon_filter.get_data()


@router.put("", response_model=LexiconData)
def replace_lexicon(body: LexiconReplaceRequest) -> LexiconData:
    return lexicon_filter.replace_all(body.categories)


@router.post("/categories/{l1_name}", response_model=LexiconData)
def add_category(l1_name: str) -> LexiconData:
    return lexicon_filter.add_category(l1_name)


@router.delete("/categories/{l1_name}", response_model=LexiconData)
def delete_category(l1_name: str) -> LexiconData:
    return lexicon_filter.delete_category(l1_name)


@router.post("/categories/{l1_name}/children", response_model=LexiconData)
def upsert_level2(l1_name: str, body: Level2UpsertRequest) -> LexiconData:
    try:
        return lexicon_filter.upsert_level2(l1_name, body.name, body.keywords)
    except KeyError as e:
        _raise(e)


@router.delete("/categories/{l1_name}/children/{l2_name}", response_model=LexiconData)
def delete_level2(l1_name: str, l2_name: str) -> LexiconData:
    try:
        return lexicon_filter.delete_level2(l1_name, l2_name)
    except KeyError as e:
        _raise(e)


@router.post("/categories/{l1_name}/children/{l2_name}/keywords", response_model=LexiconData)
def add_keywords(l1_name: str, l2_name: str, body: KeywordsModifyRequest) -> LexiconData:
    try:
        return lexicon_filter.add_keywords(l1_name, l2_name, body.keywords)
    except KeyError as e:
        _raise(e)


@router.delete("/categories/{l1_name}/children/{l2_name}/keywords", response_model=LexiconData)
def delete_keywords(l1_name: str, l2_name: str, body: KeywordsModifyRequest) -> LexiconData:
    try:
        return lexicon_filter.delete_keywords(l1_name, l2_name, body.keywords)
    except KeyError as e:
        _raise(e)


@router.post("/webhook/reload", response_model=LexiconData)
def webhook_reload() -> LexiconData:
    """Webhook 接口：远端词库更新时调用此接口刷新本地缓存。"""
    return lexicon_filter.reload_from_source()
