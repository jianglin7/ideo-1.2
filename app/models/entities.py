from pydantic import BaseModel, Field
from typing import List, Optional


class TextSegment(BaseModel):
    """文本片段"""
    text: str
    start_time: float
    end_time: float


class ValueJudgmentRequestObject(BaseModel):
    """价值观判断请求对象"""
    course_name: Optional[str] = Field(default=None, description="课程名称")
    textSegments: List[TextSegment] = Field(description="文本分段列表")
