from pydantic import BaseModel, Field, field_validator

from app.models.domain.common import ASRSegment


class BlacklistCategory(BaseModel):
    name: str
    keywords: list[str] = Field(default_factory=list)

    @field_validator("keywords", mode="before")
    @classmethod
    def convert_keywords_to_str(cls, v):
        if isinstance(v, list):
            return [str(item) if not isinstance(item, str) else item for item in v]
        return v


class BlacklistData(BaseModel):
    categories: list[BlacklistCategory] = Field(default_factory=list)


class BlacklistKeyword(BaseModel):
    category: str = Field(description="实体库名称")
    keyword: str = Field(description="命中的关键词")


class BlacklistHit(BaseModel):
    start_time: str = Field(description="开始时间")
    end_time: str = Field(description="结束时间")
    text: str = Field(description="原始文本内容")
    keywords: list[BlacklistKeyword] = Field(description="命中的关键词列表")


class BlacklistCheckRequest(BaseModel):
    segments: list[ASRSegment] = Field(description="ASR 转录片段列表")
    window_seconds: int = Field(default=60, gt=0, description="切片窗口大小（秒）")


class BlacklistCheckResponse(BaseModel):
    request_id: str = Field(default="", description="请求ID")
    hits: list[BlacklistHit] = Field(description="命中的黑名单记录")
