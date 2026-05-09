import asyncio

from fastapi import APIRouter, Query

from app.core.config import settings
from app.core.exceptions import RequestTimeoutException
from app.infra.llm.metrics import track_service_call
from app.models.schemas import (
    RedlineCheckRequest,
    RedlineCheckResponse,
    RedlineRule,
    RedlineRuleCreateRequest,
    RedlineRuleData,
    RedlineRuleUpdateRequest,
)
from app.modules.ideology_redline import usecase

router = APIRouter(prefix="/ideology-redline", tags=["ideology-redline"])


@router.post("/check", response_model=RedlineCheckResponse)
@track_service_call("ideology_redline_check")
async def check_redline(body: RedlineCheckRequest) -> RedlineCheckResponse:
    timeout = (
        settings.timeouts.ideology_redline_timeout_seconds
        or settings.timeouts.request_timeout_seconds
    )
    try:
        return await asyncio.wait_for(usecase.run_redline_check(body), timeout=timeout)
    except asyncio.TimeoutError:
        raise RequestTimeoutException("思政红线检测请求超时，请减少输入数据量或稍后重试")


@router.get("/rules", response_model=RedlineRuleData)
def list_rules(
    enabled: bool | None = Query(default=None, description="按启用状态过滤"),
    risk_level: str | None = Query(default=None, description="按风险等级过滤"),
) -> RedlineRuleData:
    return usecase.list_rules(enabled=enabled, risk_level=risk_level)


@router.post("/rules", response_model=RedlineRule)
def create_rule(body: RedlineRuleCreateRequest) -> RedlineRule:
    return usecase.create_rule(body)


@router.get("/rules/{rule_id}", response_model=RedlineRule)
def get_rule(rule_id: str) -> RedlineRule:
    return usecase.get_rule(rule_id)


@router.put("/rules/{rule_id}", response_model=RedlineRule)
def update_rule(rule_id: str, body: RedlineRuleUpdateRequest) -> RedlineRule:
    return usecase.update_rule(rule_id, body)


@router.delete("/rules/{rule_id}", response_model=RedlineRuleData)
def delete_rule(rule_id: str) -> RedlineRuleData:
    usecase.delete_rule(rule_id)
    return usecase.list_rules()


@router.post("/rules/{rule_id}/enable", response_model=RedlineRule)
def enable_rule(rule_id: str) -> RedlineRule:
    return usecase.set_enabled(rule_id, True)


@router.post("/rules/{rule_id}/disable", response_model=RedlineRule)
def disable_rule(rule_id: str) -> RedlineRule:
    return usecase.set_enabled(rule_id, False)


@router.post("/webhook/reload", response_model=RedlineRuleData)
def webhook_reload() -> RedlineRuleData:
    return usecase.reload()
