from pydantic import BaseModel, Field

from app.models.domain.common import UsageInfo


class TextSegment(BaseModel):
    start_time: float | str
    end_time: float | str
    text: str


class ValueJudgmentRequestObject(BaseModel):
    course_name: str | None = Field(default=None, description="课程名称")
    textSegments: list[TextSegment] = Field(description="文本分段列表")
    window_seconds: float = Field(default=60.0, gt=0, description="短句合并时间窗口（秒）")


class ValueJudgmentRequest(BaseModel):
    course_name: str = Field(default="", description="课程名称(可选)")
    segments: list[TextSegment] = Field(description="文本片段列表")
    window_seconds: float = Field(default=60.0, gt=0, description="短句合并时间窗口（秒）")


class AbnormalContent(BaseModel):
    text: str
    start_time: str
    end_time: str
    reason: str


class AbnormalInfo(BaseModel):
    abnormal_type: int = Field(ge=0, le=5, description="异常类型 0-5，0表示大模型使用规范问题")
    abnormal_type_name: str = Field(description="异常类型名称")
    content: list[AbnormalContent]


class ValueJudgmentResult(BaseModel):
    abnormal: bool
    info: list[AbnormalInfo] = Field(default_factory=list)


class ValueJudgmentResponse(BaseModel):
    request_id: str = Field(default="", description="请求ID")
    model: str
    result: ValueJudgmentResult
    usage: UsageInfo = Field(default_factory=UsageInfo)
