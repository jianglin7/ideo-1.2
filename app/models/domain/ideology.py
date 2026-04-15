from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.models.domain.common import ASRSegment, UsageInfo


class ScoringConfig(BaseModel):
    weight_density: float = Field(default=50.0, ge=0)
    weight_quality: float = Field(default=30.0, ge=0)
    weight_breadth: float = Field(default=20.0, ge=0)
    density_baseline_sec: float = Field(default=180.0, gt=0)
    breadth_baseline_count: int = Field(default=2, gt=0)


class ASRInput(BaseModel):
    segments: list[ASRSegment]
    window_seconds: int = Field(default=60, gt=0, description="切片窗口大小（秒）")
    scoring: ScoringConfig | None = None


class Slice(BaseModel):
    start_time: float
    end_time: float
    text: str


class SliceAnalysis(BaseModel):
    start_time: str
    end_time: str
    text: str = ""
    has_ideology: bool
    dimensions: list[str] = Field(default_factory=list)
    naturalness: Literal["高", "中", "低"] = "低"
    summary: str = ""
    evidence: str = ""
    highlights: list[str] = Field(default_factory=list)


class ScoreDetail(BaseModel):
    d1_density: float = Field(description="时间密度得分 0-100")
    d2_quality: float = Field(description="融入质量得分 0-100")
    d3_breadth: float = Field(description="维度广度得分 0-100")
    total: float = Field(description="加权总分 0-100")


class AnalysisReport(BaseModel):
    request_id: str = Field(default="", description="请求ID")
    total_seconds: str
    ideology_seconds: str
    ideology_slices: list[SliceAnalysis]
    score: ScoreDetail
    usage: UsageInfo = Field(default_factory=UsageInfo)


class LexiconLevel2(BaseModel):
    name: str
    keywords: list[str] = Field(default_factory=list)

    @field_validator("keywords", mode="before")
    @classmethod
    def convert_keywords_to_str(cls, v):
        if isinstance(v, list):
            return [str(item) if not isinstance(item, str) else item for item in v]
        return v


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
