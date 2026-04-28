import asyncio
import logging

from app.core.config import settings
from app.core.exceptions import BadRequestException
from app.infra.llm import client as llm_client
from app.middleware.request_id import get_request_id
from app.models.schemas import (
    StanceCheckRequest,
    StanceCheckResponse,
    StanceCheckResult,
    StanceRule,
    StanceSegmentResult,
)

logger = logging.getLogger(__name__)

_semaphore: asyncio.Semaphore | None = None

SENSITIVITY_HINTS = {
    "高灵敏度": "采用高灵敏度模式，宁可错报，不可漏报。对任何可疑表述都应标记为违规。",
    "均衡模式": "采用均衡模式，进行标准语义匹配，合理判断是否违规。",
    "低灵敏度": "采用低灵敏度模式，仅拦截极端确凿的违规内容，避免误报。",
}


def _get_semaphore() -> asyncio.Semaphore:
    global _semaphore
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(settings.llm_max_concurrency)
    return _semaphore


def _load_prompt() -> str:
    path = settings.stance_prompt_path
    if path.exists():
        return path.read_text(encoding="utf-8")
    logger.warning(f"立场研判 prompt 文件不存在: {path}")
    return "你是一个立场研判助手，请根据规则判断文本是否存在违规内容。"


async def check_stance(text: str, rule: StanceRule, sensitivity: str) -> StanceCheckResult:
    try:
        system_prompt = _load_prompt()
        user_content = f"""请根据以下规则判断文本是否违规：

规则名称：{rule.name}
规则释义：{rule.definition}

敏感度设置：{SENSITIVITY_HINTS.get(sensitivity, SENSITIVITY_HINTS['均衡模式'])}

待检测文本：
{text}

请返回 JSON 格式：
{{
  "is_violation": true/false,
  "confidence": "高/中/低",
  "evidence": "判定依据说明"
}}"""

        async with _get_semaphore():
            result = await llm_client.call_llm(user_message=user_content, system_prompt=system_prompt)

        logger.info(f"[立场研判] 规则: {rule.name}, LLM 原始返回: {result}")

        if "content" in result and "is_violation" not in result:
            content_text = str(result.get("content", ""))
            if any(keyword in content_text for keyword in ["无法", "不能", "拒绝", "无法为你提供", "抱歉"]):
                return StanceCheckResult(
                    rule_name=rule.name,
                    is_violation=True,
                    confidence="高",
                    evidence="LLM 拒绝分析该内容，可能触发安全策略",
                )

        if not isinstance(result, dict) or "is_violation" not in result:
            return StanceCheckResult(rule_name=rule.name, is_violation=False, confidence="低", evidence="LLM 返回格式异常")

        is_violation = result.get("is_violation", False)
        if not isinstance(is_violation, bool):
            is_violation = False

        confidence = result.get("confidence", "低")
        if not isinstance(confidence, str) or confidence not in ("高", "中", "低"):
            confidence = "低"

        evidence = result.get("evidence", "无判定依据")
        if not isinstance(evidence, str):
            evidence = "无判定依据"

        return StanceCheckResult(rule_name=rule.name, is_violation=is_violation, confidence=confidence, evidence=evidence)
    except Exception as e:
        logger.error(f"立场研判失败（规则：{rule.name}）: {e}")
        return StanceCheckResult(
            rule_name=rule.name,
            is_violation=(sensitivity == "高灵敏度"),
            confidence="低",
            evidence=f"检测失败: {str(e)}",
        )


async def run_stance_check(body: StanceCheckRequest) -> StanceCheckResponse:
    llm_client.reset_usage()
    request_id = get_request_id()

    if not body.segments:
        raise BadRequestException("segments 不能为空")
    if len(body.segments) > settings.business_limits.max_segments:
        raise BadRequestException(f"segments 数量不能超过 {settings.business_limits.max_segments}")

    tasks = []
    for i, seg in enumerate(body.segments):
        if not seg.text.strip():
            raise BadRequestException(f"segment[{i}] 文本不能为空")
        if len(seg.text) > settings.business_limits.max_segment_text_length_long:
            raise BadRequestException(
                f"segment[{i}] 文本长度不能超过 {settings.business_limits.max_segment_text_length_long} 字符"
            )
        if not seg.rule.name.strip():
            raise BadRequestException(f"segment[{i}] 规则名称不能为空")
        if not seg.rule.definition.strip():
            raise BadRequestException(f"segment[{i}] 规则释义不能为空")
        try:
            start = float(seg.start_time)
            end = float(seg.end_time)
            if start < 0 or end < 0:
                raise BadRequestException(f"segment[{i}] 时间不能为负数")
            if start >= end:
                raise BadRequestException(f"segment[{i}] start_time 必须小于 end_time")
        except (ValueError, TypeError):
            raise BadRequestException(f"segment[{i}] 时间格式错误")
        tasks.append(check_stance(seg.text, seg.rule, body.sensitivity))

    results = []
    for i in range(0, len(tasks), 50):
        results.extend(await asyncio.gather(*tasks[i:i + 50]))

    segment_results = [
        StanceSegmentResult(
            start_time=str(seg.start_time),
            end_time=str(seg.end_time),
            text=seg.text,
            rule_name=result.rule_name,
            is_violation=result.is_violation,
            confidence=result.confidence,
            evidence=result.evidence,
        )
        for seg, result in zip(body.segments, results)
    ]

    return StanceCheckResponse(results=segment_results, usage=llm_client.get_usage(), request_id=request_id)
