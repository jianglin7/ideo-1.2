from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.models.domain.common import ASRSegment, UsageInfo


class IdeologyScoringConfig(BaseModel):
    weight_density: float = Field(default=50.0, ge=0)
    weight_quality: float = Field(default=30.0, ge=0)
    weight_breadth: float = Field(default=20.0, ge=0)
    density_baseline_sec: float = Field(default=180.0, gt=0)
    breadth_baseline_count: int = Field(default=2, gt=0)


class IdeologyEmbeddingConfig(BaseModel):
    """embedding 语义召回配置；不传则不启用，传入后字段可部分覆盖默认配置。"""

    enabled: bool = Field(default=False, description="是否启用 embedding 语义召回")
    top_k: int | None = Field(
        default=None, ge=1, le=50, description="召回 top_k，留空使用 .env 默认"
    )
    threshold: float | None = Field(
        default=None, ge=-1.0, le=1.0, description="相似度阈值，留空使用 .env 默认"
    )


class IdeologyEvalRequest(BaseModel):
    segments: list[ASRSegment]
    window_seconds: int = Field(default=60, gt=0, description="切片窗口大小（秒）")
    scoring: IdeologyScoringConfig | None = None
    embedding: IdeologyEmbeddingConfig | None = Field(
        default=None,
        description="embedding 语义召回配置；为空或 enabled=false 时使用关键词精确匹配",
    )


class Slice(BaseModel):
    start_time: float
    end_time: float
    text: str


class IdeologySliceResult(BaseModel):
    start_time: str
    end_time: str
    text: str = ""
    has_ideology: bool
    dimensions: list[str] = Field(default_factory=list)
    naturalness: Literal["高", "中", "低"] = "低"
    summary: str = ""
    evidence: str = ""
    highlights: list[str] = Field(default_factory=list)


class IdeologyScore(BaseModel):
    d1_density: float = Field(description="时间密度得分 0-100")
    d2_quality: float = Field(description="融入质量得分 0-100")
    d3_breadth: float = Field(description="维度广度得分 0-100")
    total: float = Field(description="加权总分 0-100")


class IdeologyEvalResponse(BaseModel):
    request_id: str = Field(default="", description="请求ID")
    total_seconds: str
    ideology_seconds: str
    ideology_slices: list[IdeologySliceResult]
    score: IdeologyScore
    usage: UsageInfo = Field(default_factory=UsageInfo)


class IdeologyLexiconDimension(BaseModel):
    name: str
    keywords: list[str] = Field(default_factory=list)

    @field_validator("keywords", mode="before")
    @classmethod
    def convert_keywords_to_str(cls, v):
        if isinstance(v, list):
            return [str(item) if not isinstance(item, str) else item for item in v]
        return v


class IdeologyLexiconCategory(BaseModel):
    name: str
    children: list[IdeologyLexiconDimension] = Field(default_factory=list)


class IdeologyLexiconData(BaseModel):
    categories: list[IdeologyLexiconCategory] = Field(default_factory=list)


class IdeologyDimensionUpsertRequest(BaseModel):
    name: str
    keywords: list[str] = Field(default_factory=list)


class KeywordsModifyRequest(BaseModel):
    keywords: list[str]


class IdeologyLexiconReplaceRequest(BaseModel):
    categories: list[IdeologyLexiconCategory]
