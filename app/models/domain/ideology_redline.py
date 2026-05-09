from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

from app.models.domain.common import ASRSegment, UsageInfo


class RedlineJudgmentMode(str, Enum):
    """思政红线规则触发后的研判方式"""

    rule_direct = "rule_direct"
    llm_stance = "llm_stance"
    llm_context = "llm_context"


RedlineRiskLevel = Literal["极高风险", "高风险", "中风险"]
RedlineSensitivity = Literal["高灵敏度", "均衡模式", "低灵敏度"]


class RedlineRule(BaseModel):
    id: str = Field(description="规则 ID")
    name: str = Field(description="规则名称")
    risk_level: RedlineRiskLevel = Field(description="风险等级")
    business_scenario: str = Field(default="", description="业务场景描述")
    enabled: bool = Field(default=True, description="是否启用")
    category_names: list[str] = Field(description="命中实体库名（AND，全命中触发）")
    judgment_mode: RedlineJudgmentMode = Field(description="研判方式")


class RedlineRuleData(BaseModel):
    rules: list[RedlineRule] = Field(default_factory=list)


class RedlineRuleCreateRequest(BaseModel):
    name: str = Field(description="规则名称")
    risk_level: RedlineRiskLevel = Field(description="风险等级")
    business_scenario: str = Field(default="", description="业务场景描述")
    enabled: bool = Field(default=True, description="是否启用")
    category_names: list[str] = Field(description="命中实体库名（AND，全命中触发）")
    judgment_mode: RedlineJudgmentMode = Field(description="研判方式")


class RedlineRuleUpdateRequest(BaseModel):
    name: str | None = None
    risk_level: RedlineRiskLevel | None = None
    business_scenario: str | None = None
    enabled: bool | None = None
    category_names: list[str] | None = None
    judgment_mode: RedlineJudgmentMode | None = None


class RedlineCheckRequest(BaseModel):
    segments: list[ASRSegment] = Field(description="ASR 转录片段列表")
    window_seconds: int = Field(default=60, gt=0, description="切片窗口大小（秒）")
    sensitivity: RedlineSensitivity = Field(
        default="均衡模式", description="LLM 研判敏感度，仅作用于 llm_stance / llm_context"
    )


class RedlineKeywordHit(BaseModel):
    category: str = Field(description="实体库名称")
    keyword: str = Field(description="命中的关键词")


class RedlineRuleHit(BaseModel):
    rule_id: str
    rule_name: str
    risk_level: RedlineRiskLevel
    business_scenario: str
    judgment_mode: RedlineJudgmentMode
    start_time: str
    end_time: str
    text: str = Field(description="命中切片的原始文本")
    hit_categories: list[str] = Field(description="本次触发命中的实体库")
    hit_keywords: list[RedlineKeywordHit] = Field(description="本次触发命中的关键词")
    is_violation: bool = Field(description="是否违规")
    confidence: Literal["高", "中", "低"] = Field(description="置信度")
    evidence: str = Field(description="判定依据")


class RedlineCheckResponse(BaseModel):
    request_id: str = Field(default="", description="请求 ID")
    hits: list[RedlineRuleHit] = Field(description="命中并完成研判的记录")
    usage: UsageInfo = Field(default_factory=UsageInfo)
