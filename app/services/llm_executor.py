from typing import Tuple, Dict, Optional
from app.services import llm_client


async def chat_raw(
    system_prompt: str,
    user_prompt: str,
    max_tokens: int = 2048,
    temperature: float = 0.7,
    top_p: float = 1.0,
    presence_penalty: float = 0.0,
    response_format: Optional[dict] = None,
    extra_body: Optional[dict] = None
) -> Tuple[str, Dict[str, int]]:
    """
    调用 LLM 的原始接口

    Returns:
        (content, usage)
    """
    try:
        result = await llm_client.call_llm(
            user_message=user_prompt,
            system_prompt=system_prompt
        )

        # call_llm 返回的是解析后的 JSON 对象（字典）
        # 需要转换回字符串
        if isinstance(result, dict):
            import json
            # 提取 usage 字段（如果存在）
            usage = result.pop("usage", {
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0
            })
            content = json.dumps(result, ensure_ascii=False)
        else:
            content = str(result)
            usage = {
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0
            }

        return content, usage
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"[chat_raw] LLM 调用异常: {e}")
        raise
