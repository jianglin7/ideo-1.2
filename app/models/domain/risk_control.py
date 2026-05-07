from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

from app.models.domain.common import ASRSegment, UsageInfo


class JudgmentMode(str, Enum):
    """风控规则触发后的研判方式"""

    rule_direct = "rule_direct"
    llm_stance = "llm_stance"
    llm_context = "llm_context"


RiskLevel = Literal["极高风险", "高风险", "中风险"]


class RiskRule(BaseModel):
    id: str = Field(description="规则 ID")
    name: str = Field(description="规则名称")
    risk_level: RiskLevel = Field(description="风险等级")
    business_scenario: str = Field(default="", description="业务场景描述")
    enabled: bool = Field(default=True, description="是否启用")
    category_names: list[str] = Field(description="命中实体库名（AND，全命中触发）")
    judgment_mode: JudgmentMode = Field(description="研判方式")
    created_at: str = Field(default="", description="创建时间")
    updated_at: str = Field(default="", description="更新时间")


class RiskRuleData(BaseModel):
    rules: list[RiskRule] = Field(default_factory=list)


class RiskRuleCreateRequest(BaseModel):
    name: str = Field(description="规则名称")
    risk_level: RiskLevel = Field(description="风险等级")
    business_scenario: str = Field(default="", description="业务场景描述")
    enabled: bool = Field(default=True, description="是否启用")
    category_names: list[str] = Field(description="命中实体库名（AND，全命中触发）")
    judgment_mode: JudgmentMode = Field(description="研判方式")


class RiskRuleUpdateRequest(BaseModel):
    name: str | None = None
    risk_level: RiskLevel | None = None
    business_scenario: str | None = None
    enabled: bool | None = None
    category_names: list[str] | None = None
    judgment_mode: JudgmentMode | None = None


class RiskCheckRequest(BaseModel):
    segments: list[ASRSegment] = Field(description="ASR 转录片段列表")
    window_seconds: int = Field(default=60, gt=0, description="切片窗口大小（秒）")


class RiskKeywordHit(BaseModel):
    category: str = Field(description="实体库名称")
    keyword: str = Field(description="命中的关键词")


class RiskRuleHit(BaseModel):
    rule_id: str
    rule_name: str
    risk_level: RiskLevel
    business_scenario: str
    judgment_mode: JudgmentMode
    start_time: str
    end_time: str
    text: str = Field(description="命中切片的原始文本")
    hit_categories: list[str] = Field(description="本次触发命中的实体库")
    hit_keywords: list[RiskKeywordHit] = Field(description="本次触发命中的关键词")
    is_violation: bool = Field(description="是否违规")
    confidence: Literal["高", "中", "低"] = Field(description="置信度")
    evidence: str = Field(description="判定依据")


class RiskCheckResponse(BaseModel):
    request_id: str = Field(default="", description="请求 ID")
    hits: list[RiskRuleHit] = Field(description="命中并完成研判的记录")
    usage: UsageInfo = Field(default_factory=UsageInfo)
