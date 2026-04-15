from pydantic import BaseModel


class ASRSegment(BaseModel):
    start_time: float | str
    end_time: float | str
    text: str


class UsageInfo(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
