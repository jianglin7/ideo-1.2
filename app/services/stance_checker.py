import logging
import asyncio
from pathlib import Path
from app.models.schemas import StanceRule, StanceCheckResult
from app.services import llm_client
from app.core.config import settings

logger = logging.getLogger(__name__)

# 立场研判并发限制（复用 LLM 并发配置）
_semaphore: asyncio.Semaphore | None = None


def _get_semaphore() -> asyncio.Semaphore:
    global _semaphore
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(settings.llm_max_concurrency)
    return _semaphore


def _load_prompt() -> str:
    """加载立场研判提示词"""
    path = Path(__file__).parent.parent.parent / "prompts" / "stance_check.md"
    if path.exists():
        return path.read_text(encoding="utf-8")
    return "你是一个立场研判助手，请根据规则判断文本是否存在违规内容。"


async def check_stance(text: str, rule: StanceRule, sensitivity: str) -> StanceCheckResult:
    """对单条规则进行立场研判"""
    try:
        system_prompt = _load_prompt()

        # 根据敏感度调整提示
        sensitivity_hint = {
            "高灵敏度": "采用高灵敏度模式，宁可错报，不可漏报。对任何可疑表述都应标记为违规。",
            "均衡模式": "采用均衡模式，进行标准语义匹配，合理判断是否违规。",
            "低灵敏度": "采用低灵敏度模式，仅拦截极端确凿的违规内容，避免误报。"
        }

        user_content = f"""请根据以下规则判断文本是否违规：

规则名称：{rule.name}
规则释义：{rule.definition}

敏感度设置：{sensitivity_hint.get(sensitivity, sensitivity_hint["均衡模式"])}

待检测文本：
{text}

请返回 JSON 格式：
{{
  "is_violation": true/false,
  "confidence": "高/中/低",
  "evidence": "判定依据说明"
}}"""

        # 使用 semaphore 限流和 system_prompt
        async with _get_semaphore():
            result = await llm_client.call_llm(user_content, system_prompt)

        return StanceCheckResult(
            rule_name=rule.name,
            is_violation=result.get("is_violation", False),
            confidence=result.get("confidence", "低"),
            evidence=result.get("evidence", "")
        )
    except Exception as e:
        logger.error(f"立场研判失败（规则：{rule.name}）: {e}")
        # 降级处理：返回未违规
        return StanceCheckResult(
            rule_name=rule.name,
            is_violation=False,
            confidence="低",
            evidence=f"检测失败: {str(e)}"
        )
