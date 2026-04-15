from typing import Literal

from pydantic import BaseModel, Field

from app.models.domain.common import UsageInfo


class StanceRule(BaseModel):
    name: str = Field(description="规则名称")
    definition: str = Field(description="规则释义")


class StanceSegment(BaseModel):
    start_time: float | str = Field(description="开始时间")
    end_time: float | str = Field(description="结束时间")
    text: str = Field(description="待检测文本")
    rule: StanceRule = Field(description="检测规则")


class StanceCheckRequest(BaseModel):
    segments: list[StanceSegment] = Field(description="待检测片段列表（每个片段对应一个规则）")
    sensitivity: Literal["高灵敏度", "均衡模式", "低灵敏度"] = Field(
        default="均衡模式", description="大模型研判敏感度"
    )


class StanceCheckResult(BaseModel):
    rule_name: str = Field(description="命中的规则名称")
    is_violation: bool = Field(description="是否违规")
    confidence: Literal["高", "中", "低"] = Field(description="置信度")
    evidence: str = Field(description="判定依据")


class StanceSegmentResult(BaseModel):
    start_time: str
    end_time: str
    text: str = Field(description="原始文本")
    rule_name: str = Field(description="检测规则名称")
    is_violation: bool = Field(description="是否违规")
    confidence: Literal["高", "中", "低"] = Field(description="置信度")
    evidence: str = Field(description="判定依据")


class StanceCheckResponse(BaseModel):
    request_id: str = Field(default="", description="请求ID")
    results: list[StanceSegmentResult] = Field(description="各片段的检测结果")
    usage: UsageInfo = Field(default_factory=UsageInfo)
