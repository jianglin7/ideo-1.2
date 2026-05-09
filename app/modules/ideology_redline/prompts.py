"""思政红线检测用到的所有提示词。"""

import logging
from pathlib import Path

from app.core.config import settings
from app.models.schemas import RedlineRule, Slice

logger = logging.getLogger(__name__)

_STANCE_SYSTEM_FALLBACK = "你是一个思政红线立场研判助手，请根据规则判断文本是否构成违规。"
_CONTEXT_SYSTEM_FALLBACK = "你是一个上下文语境研判助手，请结合完整上下文判断文本是否构成违规。"

_SENSITIVITY_HINTS = {
    "高灵敏度": "采用高灵敏度模式，宁可错报，不可漏报。对任何可疑表述都应倾向标记为违规。",
    "均衡模式": "采用均衡模式，进行标准语义匹配，结合规则和语境合理判断是否违规。",
    "低灵敏度": "采用低灵敏度模式，仅拦截极端确凿的违规内容，避免误报正常教学、引用或讨论。",
}

_STANCE_USER_TEMPLATE = """\
请根据以下思政红线规则与命中实体库，判断目标片段是否违规：

规则名称：{rule_name}
风险等级：{risk_level}
业务场景描述：{business}

命中实体库与关键词（已 AND 全命中）：
{keywords_block}

敏感度设置：
{sensitivity_hint}

目标片段：
{text}

请仅返回如下 JSON：
{{
  "is_violation": true/false,
  "confidence": "高/中/低",
  "evidence": "判定依据"
}}"""

_CONTEXT_USER_TEMPLATE = """\
请结合上下文判断目标片段是否构成违规：

规则名称：{rule_name}
风险等级：{risk_level}
业务场景描述：{business}

命中实体库与关键词（已 AND 全命中）：
{keywords_block}

敏感度设置：
{sensitivity_hint}

前文上下文：
{prev_block}

目标片段：
{target_block}

后文上下文：
{next_block}

请仅返回如下 JSON：
{{
  "is_violation": true/false,
  "confidence": "高/中/低",
  "evidence": "结合上下文的判定依据"
}}"""


def load_stance_system_prompt() -> str:
    """加载思政红线立场研判 system prompt（热更新，缺失回退）。"""
    return _read_prompt_file(
        path=settings.ideology_redline_stance_prompt_path,
        fallback=_STANCE_SYSTEM_FALLBACK,
        label="立场语义研判",
    )


def load_context_system_prompt() -> str:
    """加载上下文语境研判 system prompt（热更新，缺失回退）。"""
    return _read_prompt_file(
        path=settings.ideology_redline_context_prompt_path,
        fallback=_CONTEXT_SYSTEM_FALLBACK,
        label="上下文研判",
    )


def _read_prompt_file(*, path: Path, fallback: str, label: str) -> str:
    if path.exists():
        return path.read_text(encoding="utf-8")
    logger.warning(f"思政红线检测{label} prompt 文件不存在: {path}")
    return fallback


def build_stance_user_prompt(
    rule: RedlineRule,
    target: Slice,
    by_category: dict[str, list[str]],
    sensitivity: str,
) -> str:
    """构造 llm_stance 模式的 user prompt。"""
    return _STANCE_USER_TEMPLATE.format(
        rule_name=rule.name,
        risk_level=rule.risk_level,
        business=rule.business_scenario or "（无）",
        keywords_block=_format_keyword_block(rule, by_category),
        sensitivity_hint=_format_sensitivity_hint(sensitivity),
        text=target.text,
    )


def build_context_user_prompt(
    rule: RedlineRule,
    target: Slice,
    prev_slices: list[Slice],
    next_slices: list[Slice],
    by_category: dict[str, list[str]],
    sensitivity: str,
) -> str:
    """构造 llm_context 模式的 user prompt（含前后切片）。"""
    return _CONTEXT_USER_TEMPLATE.format(
        rule_name=rule.name,
        risk_level=rule.risk_level,
        business=rule.business_scenario or "（无）",
        keywords_block=_format_keyword_block(rule, by_category),
        sensitivity_hint=_format_sensitivity_hint(sensitivity),
        prev_block=_format_slices(prev_slices),
        target_block=_format_slices([target]),
        next_block=_format_slices(next_slices),
    )


def build_rule_direct_evidence(
    rule: RedlineRule, by_category: dict[str, list[str]]
) -> str:
    """规则直判模式的 evidence 文案（不调 LLM，本地拼装）。"""
    parts = [
        f"{cat_name}（{', '.join(by_category[cat_name])}）"
        for cat_name in rule.category_names
        if by_category.get(cat_name)
    ]
    return "命中实体库 " + "、".join(parts) + "，按规则直判"


def _format_keyword_block(rule: RedlineRule, by_category: dict[str, list[str]]) -> str:
    """将命中关键词按 rule.category_names 顺序渲染为多行列表。"""
    return "\n".join(
        f"- {cat_name}：{', '.join(by_category.get(cat_name, []))}"
        for cat_name in rule.category_names
    )


def _format_sensitivity_hint(sensitivity: str) -> str:
    return _SENSITIVITY_HINTS.get(sensitivity, _SENSITIVITY_HINTS["均衡模式"])


def _format_slices(slices: list[Slice]) -> str:
    """将切片列表渲染为 `[start-end] text` 多行；空列表显示 `（无）`。"""
    if not slices:
        return "（无）"
    return "\n".join(
        f"[{float(s.start_time):.1f}-{float(s.end_time):.1f}] {s.text}" for s in slices
    )
