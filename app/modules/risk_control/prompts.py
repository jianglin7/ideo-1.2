"""风控研判用到的所有提示词。

- 系统提示词（system prompt）：从 `app/prompts/*.md` 读取，热更新；缺失时回退到本文件常量。
- 用户提示词（user prompt）：用结构化模板 + 内部格式化器构造，确保与切片/规则数据强类型解耦。
"""

import logging
from pathlib import Path

from app.core.config import settings
from app.models.schemas import RiskRule, Slice

logger = logging.getLogger(__name__)


# ── 系统提示词回退默认值（仅在 .md 文件缺失时使用）────────────────────

_STANCE_SYSTEM_FALLBACK = (
    "你是一个立场研判助手，请根据规则判断文本是否存在违规内容。"
)

_CONTEXT_SYSTEM_FALLBACK = (
    "你是一个上下文语境研判助手，请结合完整上下文判断文本是否构成违规。"
)


# ── 用户提示词模板（仅做字段替换；动态部分由格式化器生成）──────────────

_STANCE_USER_TEMPLATE = """\
请根据以下风控规则与命中实体库，判断目标片段是否违规：

规则名称：{rule_name}
风险等级：{risk_level}
业务场景描述：{business}

命中实体库与关键词（已 AND 全命中）：
{keywords_block}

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


# ── 系统提示词加载 ────────────────────────────────────────────────


def load_stance_system_prompt() -> str:
    """加载立场研判 system prompt（热更新，缺失回退）。"""
    return _read_prompt_file(
        path=settings.stance_prompt_path,
        fallback=_STANCE_SYSTEM_FALLBACK,
        label="立场研判",
    )


def load_context_system_prompt() -> str:
    """加载上下文语境研判 system prompt（热更新，缺失回退）。"""
    return _read_prompt_file(
        path=settings.risk_context_check_prompt_path,
        fallback=_CONTEXT_SYSTEM_FALLBACK,
        label="上下文研判",
    )


def _read_prompt_file(*, path: Path, fallback: str, label: str) -> str:
    if path.exists():
        return path.read_text(encoding="utf-8")
    logger.warning(f"风控{label} prompt 文件不存在: {path}")
    return fallback


# ── 用户提示词构造 ────────────────────────────────────────────────


def build_stance_user_prompt(
    rule: RiskRule,
    target: Slice,
    by_category: dict[str, list[str]],
) -> str:
    """构造 llm_stance 模式的 user prompt。"""
    return _STANCE_USER_TEMPLATE.format(
        rule_name=rule.name,
        risk_level=rule.risk_level,
        business=rule.business_scenario or "（无）",
        keywords_block=_format_keyword_block(rule, by_category),
        text=target.text,
    )


def build_context_user_prompt(
    rule: RiskRule,
    target: Slice,
    prev_slices: list[Slice],
    next_slices: list[Slice],
    by_category: dict[str, list[str]],
) -> str:
    """构造 llm_context 模式的 user prompt（含前后切片）。"""
    return _CONTEXT_USER_TEMPLATE.format(
        rule_name=rule.name,
        risk_level=rule.risk_level,
        business=rule.business_scenario or "（无）",
        keywords_block=_format_keyword_block(rule, by_category),
        prev_block=_format_slices(prev_slices),
        target_block=_format_slices([target]),
        next_block=_format_slices(next_slices),
    )


# ── rule_direct 自动 evidence ─────────────────────────────────────


def build_rule_direct_evidence(
    rule: RiskRule, by_category: dict[str, list[str]]
) -> str:
    """规则直判模式的 evidence 文案（不调 LLM，本地拼装）。"""
    parts = [
        f"{cat_name}（{', '.join(by_category[cat_name])}）"
        for cat_name in rule.category_names
        if by_category.get(cat_name)
    ]
    return "命中实体库 " + "、".join(parts) + "，按规则直判"


# ── 内部格式化器 ──────────────────────────────────────────────────


def _format_keyword_block(rule: RiskRule, by_category: dict[str, list[str]]) -> str:
    """将命中关键词按 rule.category_names 顺序渲染为多行列表。"""
    return "\n".join(
        f"- {cat_name}：{', '.join(by_category.get(cat_name, []))}"
        for cat_name in rule.category_names
    )


def _format_slices(slices: list[Slice]) -> str:
    """将切片列表渲染为 `[start-end] text` 多行；空列表显示 `（无）`。"""
    if not slices:
        return "（无）"
    return "\n".join(
        f"[{float(s.start_time):.1f}-{float(s.end_time):.1f}] {s.text}" for s in slices
    )
