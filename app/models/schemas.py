from __future__ import annotations
from typing import Literal
from pydantic import BaseModel, Field


# ── ASR 输入 ──────────────────────────────────────────────────────────────────

class ASRSegment(BaseModel):
    start_time: float
    end_time: float
    text: str


class ASRInput(BaseModel):
    course_id: str = ""
    segments: list[ASRSegment]
    window_seconds: int = Field(default=120, gt=0, description="切片窗口大小（秒）")
    scoring: "ScoringConfig | None" = None


# ── 切片 ──────────────────────────────────────────────────────────────────────

class Slice(BaseModel):
    start_time: float
    end_time: float
    text: str


# ── LLM 分析结果 ──────────────────────────────────────────────────────────────

class SliceAnalysis(BaseModel):
    start_time: float
    end_time: float
    text: str = ""
    has_ideology: bool
    dimensions: list[str] = Field(default_factory=list)
    naturalness: Literal["高", "中", "低"] = "低"
    summary: str = ""
    evidence: str = ""
    highlights: list[str] = Field(default_factory=list)


# ── 打分 ──────────────────────────────────────────────────────────────────────

class ScoreDetail(BaseModel):
    d1_density: float = Field(description="时间密度得分 0-100")
    d2_quality: float = Field(description="融入质量得分 0-100")
    d3_breadth: float = Field(description="维度广度得分 0-100")
    total: float = Field(description="加权总分 0-100")


class AnalysisReport(BaseModel):
    course_id: str
    total_seconds: float
    ideology_seconds: float
    ideology_slices: list[SliceAnalysis]
    score: ScoreDetail
    blacklist_hits: list[BlacklistHit] = Field(default_factory=list, description="黑名单命中记录")


# ── 词库三级结构 ──────────────────────────────────────────────────────────────

class LexiconLevel2(BaseModel):
    name: str
    keywords: list[str] = Field(default_factory=list)


class LexiconLevel1(BaseModel):
    name: str
    children: list[LexiconLevel2] = Field(default_factory=list)


class LexiconData(BaseModel):
    categories: list[LexiconLevel1] = Field(default_factory=list)


class Level2UpsertRequest(BaseModel):
    name: str
    keywords: list[str] = Field(default_factory=list)


class KeywordsModifyRequest(BaseModel):
    keywords: list[str]


class LexiconReplaceRequest(BaseModel):
    categories: list[LexiconLevel1]


# ── 打分配置 ──────────────────────────────────────────────────────────────────

class ScoringConfig(BaseModel):
    weight_density: float = Field(default=50.0, ge=0)
    weight_quality: float = Field(default=30.0, ge=0)
    weight_breadth: float = Field(default=20.0, ge=0)
    density_baseline_sec: float = Field(default=180.0, gt=0)
    breadth_baseline_count: int = Field(default=2, gt=0)


# ── 立场研判 ──────────────────────────────────────────────────────────────────

class StanceRule(BaseModel):
    """立场研判规则"""
    name: str = Field(description="规则名称")
    definition: str = Field(description="规则释义")


class StanceCheckRequest(BaseModel):
    """立场研判请求"""
    text: str = Field(description="待检测文本内容")
    start_time: float = Field(description="开始时间")
    end_time: float = Field(description="结束时间")
    rules: list[StanceRule] = Field(description="立场研判规则列表")
    sensitivity: Literal["高灵敏度", "均衡模式", "低灵敏度"] = Field(
        default="均衡模式",
        description="大模型研判敏感度"
    )


class StanceCheckResult(BaseModel):
    """立场研判结果"""
    rule_name: str = Field(description="命中的规则名称")
    is_violation: bool = Field(description="是否违规")
    confidence: Literal["高", "中", "低"] = Field(description="置信度")
    evidence: str = Field(description="判定依据")


class StanceCheckResponse(BaseModel):
    """立场研判响应"""
    text: str = Field(description="原始文本")
    start_time: float = Field(description="开始时间")
    end_time: float = Field(description="结束时间")
    results: list[StanceCheckResult] = Field(description="各规则的检测结果")


# ── 黑名单 ──────────────────────────────────────────────────────────────────

class BlacklistCategory(BaseModel):
    """黑名单实体库"""
    name: str
    keywords: list[str] = Field(default_factory=list)


class BlacklistData(BaseModel):
    """黑名单数据"""
    categories: list[BlacklistCategory] = Field(default_factory=list)


class BlacklistHit(BaseModel):
    """黑名单命中记录"""
    category: str = Field(description="实体库名称")
    keyword: str = Field(description="命中的关键词")
    start_time: float = Field(description="开始时间")
    end_time: float = Field(description="结束时间")
    text: str = Field(description="原始文本内容")
