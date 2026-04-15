from __future__ import annotations
from pydantic import BaseModel, Field, field_validator
from typing import List, Optional, Literal, TypeVar



# ── ASR 输入 ──────────────────────────────────────────────────────────────────

class ASRSegment(BaseModel):
    start_time: float | str
    end_time: float | str
    text: str


class ASRInput(BaseModel):
    segments: list[ASRSegment]
    window_seconds: int = Field(default=60, gt=0, description="切片窗口大小（秒）")
    scoring: "ScoringConfig | None" = None


# ── 切片 ──────────────────────────────────────────────────────────────────────

class Slice(BaseModel):
    start_time: float
    end_time: float
    text: str


# ── LLM 分析结果 ──────────────────────────────────────────────────────────────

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


# ── 打分 ──────────────────────────────────────────────────────────────────────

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
    usage: "UsageInfo" = Field(default_factory=lambda: UsageInfo())


# ── 词库三级结构 ──────────────────────────────────────────────────────────────

class LexiconLevel2(BaseModel):
    name: str
    keywords: list[str] = Field(default_factory=list)

    @field_validator('keywords', mode='before')
    @classmethod
    def convert_keywords_to_str(cls, v):
        """自动将整数关键词转换为字符串"""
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


class StanceSegment(BaseModel):
    """立场研判片段"""
    start_time: float | str = Field(description="开始时间")
    end_time: float | str = Field(description="结束时间")
    text: str = Field(description="待检测文本")
    rule: StanceRule = Field(description="检测规则")


class StanceCheckRequest(BaseModel):
    """立场研判请求"""
    segments: list[StanceSegment] = Field(description="待检测片段列表（每个片段对应一个规则）")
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


class StanceSegmentResult(BaseModel):
    """单个片段的立场研判结果"""
    start_time: str
    end_time: str
    text: str = Field(description="原始文本")
    rule_name: str = Field(description="检测规则名称")
    is_violation: bool = Field(description="是否违规")
    confidence: Literal["高", "中", "低"] = Field(description="置信度")
    evidence: str = Field(description="判定依据")


class StanceCheckResponse(BaseModel):
    """立场研判响应"""
    request_id: str = Field(default="", description="请求ID")
    results: list[StanceSegmentResult] = Field(description="各片段的检测结果")
    usage: "UsageInfo" = Field(default_factory=lambda: UsageInfo())


# ── 价值观判断 ──────────────────────────────────────────────────────────────

class TextSegment(BaseModel):
    """文本片段"""
    start_time: float | str
    end_time: float | str
    text: str


class ValueJudgmentRequestObject(BaseModel):
    """价值观判断请求对象(内部使用)"""
    course_name: str | None = Field(default=None, description="课程名称")
    textSegments: list[TextSegment] = Field(description="文本分段列表")
    window_seconds: float = Field(default=60.0, gt=0, description="短句合并时间窗口（秒）")


class ValueJudgmentRequest(BaseModel):
    """价值观判断请求"""
    course_name: str = Field(default="", description="课程名称(可选)")
    segments: list[TextSegment] = Field(description="文本片段列表")
    window_seconds: float = Field(default=60.0, gt=0, description="短句合并时间窗口（秒）")


class AbnormalContent(BaseModel):
    """异常内容"""
    text: str
    start_time: str
    end_time: str
    reason: str


class AbnormalInfo(BaseModel):
    """异常信息"""
    abnormal_type: int = Field(ge=0, le=5, description="异常类型 0-5，0表示大模型使用规范问题")
    abnormal_type_name: str = Field(description="异常类型名称")
    content: list[AbnormalContent]


class ValueJudgmentResult(BaseModel):
    """价值观判断结果"""
    abnormal: bool
    info: list[AbnormalInfo] = Field(default_factory=list)


class UsageInfo(BaseModel):
    """使用信息"""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class ValueJudgmentResponse(BaseModel):
    """价值观判断响应"""
    request_id: str = Field(default="", description="请求ID")
    model: str
    result: ValueJudgmentResult
    usage: UsageInfo = Field(default_factory=lambda: UsageInfo())


# ── 黑名单 ──────────────────────────────────────────────────────────────────

class BlacklistCategory(BaseModel):
    """黑名单实体库"""
    name: str
    keywords: list[str] = Field(default_factory=list)

    @field_validator('keywords', mode='before')
    @classmethod
    def convert_keywords_to_str(cls, v):
        """自动将整数关键词转换为字符串"""
        if isinstance(v, list):
            return [str(item) if not isinstance(item, str) else item for item in v]
        return v


class BlacklistData(BaseModel):
    """黑名单数据"""
    categories: list[BlacklistCategory] = Field(default_factory=list)


class BlacklistKeyword(BaseModel):
    """黑名单命中的关键词"""
    category: str = Field(description="实体库名称")
    keyword: str = Field(description="命中的关键词")


class BlacklistHit(BaseModel):
    """黑名单命中记录（按切片聚合）"""
    start_time: str = Field(description="开始时间")
    end_time: str = Field(description="结束时间")
    text: str = Field(description="原始文本内容")
    keywords: list[BlacklistKeyword] = Field(description="命中的关键词列表")


class BlacklistCheckRequest(BaseModel):
    """黑名单检测请求"""
    segments: list[ASRSegment] = Field(description="ASR 转录片段列表")
    window_seconds: int = Field(default=60, gt=0, description="切片窗口大小（秒）")

class BlacklistCheckResponse(BaseModel):
    """黑名单检测响应"""
    request_id: str = Field(default="", description="请求ID")
    hits: list[BlacklistHit] = Field(description="命中的黑名单记录")


# ── 敏感词 ──────────────────────────────────────────────────────────────────

class SensitiveCategory(BaseModel):
    """敏感词分类"""
    name: str
    keywords: list[str] = Field(default_factory=list)


class SensitiveData(BaseModel):
    """敏感词数据"""
    categories: list[SensitiveCategory] = Field(default_factory=list)


class SensitiveKeyword(BaseModel):
    """敏感词命中的关键词"""
    category: str = Field(description="分类名称")
    keyword: str = Field(description="命中的关键词")


class SensitiveHit(BaseModel):
    """敏感词命中记录"""
    start_time: str = Field(description="开始时间")
    end_time: str = Field(description="结束时间")
    text: str = Field(description="原始文本内容")
    keywords: list[SensitiveKeyword] = Field(description="命中的关键词列表")


class SensitiveCheckRequest(BaseModel):
    """敏感词检测请求"""
    segments: list[ASRSegment] = Field(description="ASR 转录片段列表")
    secondary_check: bool = Field(default=False, description="是否启用 LLM 二次语义验证")


class SensitiveCheckResponse(BaseModel):
    """敏感词检测响应"""
    request_id: str = Field(default="", description="请求ID")
    hits: list[SensitiveHit] = Field(description="命中的敏感词记录")
    usage: "UsageInfo" = Field(default_factory=lambda: UsageInfo())



