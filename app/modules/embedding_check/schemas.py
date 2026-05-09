from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.schemas import ASRSegment


class EmbeddingSegmentInput(BaseModel):
    """检索接口用的切片：时间与 ideology_eval 一致可省略（默认空字符串）。"""

    model_config = ConfigDict(extra="ignore")

    start_time: float | str = ""
    end_time: float | str = ""
    text: str = Field(..., min_length=1)

    @field_validator("text", mode="before")
    @classmethod
    def strip_text(cls, v: Any) -> str:
        if v is None:
            raise ValueError("segment.text 不能为空")
        s = str(v).strip()
        if not s:
            raise ValueError("segment.text 不能为空")
        return s


class EmbeddingCheckRequest(BaseModel):
    model_config = ConfigDict(
        extra="ignore",
        json_schema_extra={
            "examples": [
                {
                    "text": "这套定位系统背后体现的是关键核心技术不能受制于人，必须走自主可控的发展道路。",
                    "top_k": 8,
                    "threshold": 0.65,
                }
            ]
        },
    )

    text: str | None = None
    segments: list[EmbeddingSegmentInput] | None = None
    top_k: int | None = Field(default=None, ge=1, le=50)
    threshold: float | None = Field(default=None, ge=-1.0, le=1.0)

    @field_validator("segments", mode="before")
    @classmethod
    def normalize_segments(cls, v: Any):
        if v is None or v == "" or v == []:
            return None
        if isinstance(v, dict):
            return [v]
        return v

    @field_validator("top_k", mode="before")
    @classmethod
    def coerce_top_k(cls, v: Any):
        if v is None or v == "":
            return None
        if isinstance(v, str):
            return int(v.strip())
        return v

    @field_validator("threshold", mode="before")
    @classmethod
    def coerce_threshold(cls, v: Any):
        if v is None or v == "":
            return None
        if isinstance(v, str):
            return float(v.strip())
        return v

    @field_validator("text", mode="before")
    @classmethod
    def normalize_text(cls, v: Any):
        if v is None:
            return None
        if isinstance(v, str):
            s = v.strip()
            return s if s else None
        return str(v).strip() or None

    @model_validator(mode="after")
    def validate_input(self):
        has_text = bool(self.text)
        has_segments = bool(self.segments)
        if not has_text and not has_segments:
            raise ValueError("text 或 segments 至少提供一个")
        return self


class EmbeddingMatchItem(BaseModel):
    keyword: str
    level1: str
    level2: str
    similarity: float


class EmbeddingSegmentMatch(BaseModel):
    text: str
    start_time: str = ""
    end_time: str = ""
    items: list[EmbeddingMatchItem] = Field(default_factory=list)


class EmbeddingCheckResponse(BaseModel):
    embedding_model: str
    threshold: float
    top_k: int
    matches: list[EmbeddingSegmentMatch] = Field(default_factory=list)


class EmbeddingRebuildResponse(BaseModel):
    status: str
    items_count: int
    embedding_model: str
    lexicon_hash: str
    index_path: str
    meta_path: str


class EmbeddingStatusResponse(BaseModel):
    enabled: bool
    cache_loaded: bool
    items_count: int
    embedding_model: str
    lexicon_hash: str
    index_path: str
    meta_path: str


# 兼容导出（其它模块若引用 ASRSegment）
__all__ = [
    "ASRSegment",
    "EmbeddingCheckRequest",
    "EmbeddingMatchItem",
    "EmbeddingSegmentMatch",
    "EmbeddingCheckResponse",
    "EmbeddingRebuildResponse",
    "EmbeddingStatusResponse",
]
