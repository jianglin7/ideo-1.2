from fastapi import APIRouter

from app.infra.llm.metrics import track_service_call
from app.models.schemas import BlacklistCheckRequest, BlacklistCheckResponse, BlacklistData, KeywordsModifyRequest
from app.modules.blacklist import usecase

router = APIRouter(prefix="/v1/blacklist", tags=["blacklist"])


@router.get("", response_model=BlacklistData)
def get_blacklist() -> BlacklistData:
    return usecase.get_blacklist()


@router.post("/webhook/reload", response_model=BlacklistData)
def webhook_reload() -> BlacklistData:
    return usecase.webhook_reload()


@router.post("/check", response_model=BlacklistCheckResponse)
@track_service_call("blacklist_check")
def check_blacklist(body: BlacklistCheckRequest) -> BlacklistCheckResponse:
    return usecase.check_blacklist(body)


@router.post("/categories/{category_name}", response_model=BlacklistData)
def add_category(category_name: str) -> BlacklistData:
    return usecase.add_category(category_name)


@router.delete("/categories/{category_name}", response_model=BlacklistData)
def delete_category(category_name: str) -> BlacklistData:
    return usecase.delete_category(category_name)


@router.post("/categories/{category_name}/keywords", response_model=BlacklistData)
def add_keywords(category_name: str, body: KeywordsModifyRequest) -> BlacklistData:
    return usecase.add_keywords(category_name, body)


@router.delete("/categories/{category_name}/keywords", response_model=BlacklistData)
def delete_keywords(category_name: str, body: KeywordsModifyRequest) -> BlacklistData:
    return usecase.delete_keywords(category_name, body)
