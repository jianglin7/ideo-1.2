from pydantic import BaseModel, Field

from app.models.domain.common import ASRSegment, UsageInfo


class SensitiveCategory(BaseModel):
    name: str
    keywords: list[str] = Field(default_factory=list)


class SensitiveData(BaseModel):
    categories: list[SensitiveCategory] = Field(default_factory=list)


class SensitiveKeyword(BaseModel):
    category: str = Field(description="分类名称")
    keyword: str = Field(description="命中的关键词")


class SensitiveHit(BaseModel):
    start_time: str = Field(description="开始时间")
    end_time: str = Field(description="结束时间")
    text: str = Field(description="原始文本内容")
    keywords: list[SensitiveKeyword] = Field(description="命中的关键词列表")


class SensitiveCheckRequest(BaseModel):
    segments: list[ASRSegment] = Field(description="ASR 转录片段列表")
    secondary_check: bool = Field(default=False, description="是否启用 LLM 二次语义验证")


class SensitiveCheckResponse(BaseModel):
    request_id: str = Field(default="", description="请求ID")
    hits: list[SensitiveHit] = Field(description="命中的敏感词记录")
    usage: UsageInfo = Field(default_factory=UsageInfo)
