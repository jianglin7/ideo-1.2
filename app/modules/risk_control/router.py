import asyncio

from fastapi import APIRouter, Query

from app.core.config import settings
from app.core.exceptions import RequestTimeoutException
from app.infra.llm.metrics import track_service_call
from app.models.schemas import (
    RiskCheckRequest,
    RiskCheckResponse,
    RiskRule,
    RiskRuleCreateRequest,
    RiskRuleData,
    RiskRuleUpdateRequest,
)
from app.modules.risk_control import usecase

router = APIRouter(prefix="/risk-control", tags=["risk-control"])


# ── 检测主接口 ────────────────────────────────────────────────────


@router.post("/check", response_model=RiskCheckResponse)
@track_service_call("risk_control_check")
async def check_risk(body: RiskCheckRequest) -> RiskCheckResponse:
    timeout = (
        settings.timeouts.risk_control_timeout_seconds
        or settings.timeouts.request_timeout_seconds
    )
    try:
        return await asyncio.wait_for(usecase.run_risk_check(body), timeout=timeout)
    except asyncio.TimeoutError:
        raise RequestTimeoutException("风控研判请求超时，请减少输入数据量或稍后重试")


# ── 规则 CRUD ────────────────────────────────────────────────────


@router.get("/rules", response_model=RiskRuleData)
def list_rules(
    enabled: bool | None = Query(default=None, description="按启用状态过滤"),
    risk_level: str | None = Query(default=None, description="按风险等级过滤"),
) -> RiskRuleData:
    return usecase.list_rules(enabled=enabled, risk_level=risk_level)


@router.post("/rules", response_model=RiskRule)
def create_rule(body: RiskRuleCreateRequest) -> RiskRule:
    return usecase.create_rule(body)


@router.get("/rules/{rule_id}", response_model=RiskRule)
def get_rule(rule_id: str) -> RiskRule:
    return usecase.get_rule(rule_id)


@router.put("/rules/{rule_id}", response_model=RiskRule)
def update_rule(rule_id: str, body: RiskRuleUpdateRequest) -> RiskRule:
    return usecase.update_rule(rule_id, body)


@router.delete("/rules/{rule_id}", response_model=RiskRuleData)
def delete_rule(rule_id: str) -> RiskRuleData:
    usecase.delete_rule(rule_id)
    return usecase.list_rules()


@router.post("/rules/{rule_id}/enable", response_model=RiskRule)
def enable_rule(rule_id: str) -> RiskRule:
    return usecase.set_enabled(rule_id, True)


@router.post("/rules/{rule_id}/disable", response_model=RiskRule)
def disable_rule(rule_id: str) -> RiskRule:
    return usecase.set_enabled(rule_id, False)


@router.post("/webhook/reload", response_model=RiskRuleData)
def webhook_reload() -> RiskRuleData:
    return usecase.reload()
