from __future__ import annotations
from typing import Literal
from pydantic import BaseModel, Field


# ── ASR 输入 ──────────────────────────────────────────────────────────────────

class ASRSegment(BaseModel):
    start: float
    end: float
    text: str


class ASRInput(BaseModel):
    course_id: str = ""
    segments: list[ASRSegment]
    window_seconds: int = Field(default=120, gt=0, description="切片窗口大小（秒）")
    scoring: "ScoringConfig | None" = None


# ── 切片 ──────────────────────────────────────────────────────────────────────

class Slice(BaseModel):
    window_start: float
    window_end: float
    text: str


# ── LLM 分析结果 ──────────────────────────────────────────────────────────────

class SliceAnalysis(BaseModel):
    window_start: float
    window_end: float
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
