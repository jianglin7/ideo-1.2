import logging
import asyncio
from pathlib import Path
from app.models.schemas import StanceRule, StanceCheckResult
from app.services import llm_client
from app.core.config import settings

logger = logging.getLogger(__name__)

# 立场研判并发限制（复用 LLM 并发配置）
_semaphore: asyncio.Semaphore | None = None

# 敏感度配置（模块级常量）
SENSITIVITY_HINTS = {
    "高灵敏度": "采用高灵敏度模式，宁可错报，不可漏报。对任何可疑表述都应标记为违规。",
    "均衡模式": "采用均衡模式，进行标准语义匹配，合理判断是否违规。",
    "低灵敏度": "采用低灵敏度模式，仅拦截极端确凿的违规内容，避免误报。"
}


def _get_semaphore() -> asyncio.Semaphore:
    global _semaphore
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(settings.llm_max_concurrency)
    return _semaphore


def _load_prompt() -> str:
    """加载立场研判提示词（每次读取，支持热更新）"""
    path = Path(__file__).parent.parent.parent / "prompts" / "stance_check.md"
    if path.exists():
        return path.read_text(encoding="utf-8")
    else:
        logger.warning(f"立场研判 prompt 文件不存在: {path}")
        return "你是一个立场研判助手，请根据规则判断文本是否存在违规内容。"


async def check_stance(text: str, rule: StanceRule, sensitivity: str) -> StanceCheckResult:
    """对单条规则进行立场研判"""
    try:
        system_prompt = _load_prompt()

        user_content = f"""请根据以下规则判断文本是否违规：

规则名称：{rule.name}
规则释义：{rule.definition}

敏感度设置：{SENSITIVITY_HINTS.get(sensitivity, SENSITIVITY_HINTS["均衡模式"])}

待检测文本：
{text}

请返回 JSON 格式：
{{
  "is_violation": true/false,
  "confidence": "高/中/低",
  "evidence": "判定依据说明"
}}"""

        # 使用 semaphore 限流
        async with _get_semaphore():
            result = await llm_client.call_llm(
                user_message=user_content,
                system_prompt=system_prompt
            )

        # 记录 LLM 原始返回
        logger.info(f"[立场研判] 规则: {rule.name}, LLM 原始返回: {result}")

        # 检查是否是 LLM 拒绝响应（返回了 content 字段而不是预期的结构）
        if "content" in result and "is_violation" not in result:
            content_text = str(result.get("content", ""))
            logger.warning(f"[立场研判] LLM 返回 content 字段: {content_text}")
            if any(keyword in content_text for keyword in ["无法", "不能", "拒绝", "无法为你提供", "抱歉"]):
                logger.warning(f"LLM 拒绝分析立场研判内容（规则：{rule.name}）")
                return StanceCheckResult(
                    rule_name=rule.name,
                    is_violation=True,
                    confidence="高",
                    evidence="LLM 拒绝分析该内容，可能触发安全策略"
                )

        # 检查返回格式是否正常
        if not isinstance(result, dict) or "is_violation" not in result:
            logger.warning(f"立场研判返回格式异常（规则：{rule.name}）")
            return StanceCheckResult(
                rule_name=rule.name,
                is_violation=False,
                confidence="低",
                evidence="LLM 返回格式异常"
            )

        # 验证字段类型
        is_violation = result.get("is_violation", False)
        if not isinstance(is_violation, bool):
            is_violation = False

        confidence = result.get("confidence", "低")
        if not isinstance(confidence, str) or confidence not in ("高", "中", "低"):
            confidence = "低"

        evidence = result.get("evidence", "无判定依据")
        if not isinstance(evidence, str):
            evidence = "无判定依据"

        return StanceCheckResult(
            rule_name=rule.name,
            is_violation=is_violation,
            confidence=confidence,
            evidence=evidence
        )
    except Exception as e:
        logger.error(f"立场研判失败（规则：{rule.name}）: {e}")
        # 技术异常：根据敏感度降级
        is_violation_on_error = (sensitivity == "高灵敏度")
        return StanceCheckResult(
            rule_name=rule.name,
            is_violation=is_violation_on_error,
            confidence="低",
            evidence=f"检测失败: {str(e)}"
        )
