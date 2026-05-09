import asyncio
import logging

from app.core.config import settings
from app.core.exceptions import BadRequestException, NotFoundException
from app.infra.llm import client as llm_client
from app.middleware.request_id import get_request_id
from app.models.schemas import (
    BlacklistData,
    RedlineCheckRequest,
    RedlineCheckResponse,
    RedlineJudgmentMode,
    RedlineKeywordHit,
    RedlineRule,
    RedlineRuleCreateRequest,
    RedlineRuleData,
    RedlineRuleHit,
    RedlineRuleUpdateRequest,
    Slice,
    UsageInfo,
)
from app.modules.blacklist import repository as blacklist_filter
from app.modules.ideology_redline import prompts, repository as rule_filter
from app.shared import slicing

logger = logging.getLogger(__name__)

_semaphore: asyncio.Semaphore | None = None


def _get_semaphore() -> asyncio.Semaphore:
    global _semaphore
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(settings.llm_max_concurrency)
    return _semaphore


def _scan_slice(
    sl: Slice, blacklist: BlacklistData
) -> tuple[list[RedlineKeywordHit], dict[str, list[str]]]:
    """对一个切片扫描所有黑名单关键词，返回命中明细与按实体库聚合结果。"""
    hits: list[RedlineKeywordHit] = []
    by_category: dict[str, list[str]] = {}
    seen: set[tuple[str, str]] = set()

    for cat in blacklist.categories:
        for keyword in cat.keywords:
            if keyword and keyword in sl.text:
                key = (cat.name, keyword)
                if key in seen:
                    continue
                seen.add(key)
                hits.append(RedlineKeywordHit(category=cat.name, keyword=keyword))
                by_category.setdefault(cat.name, []).append(keyword)
    return hits, by_category


def _judge_rule_direct(
    rule: RedlineRule, by_category: dict[str, list[str]]
) -> tuple[bool, str, str]:
    return True, "高", prompts.build_rule_direct_evidence(rule, by_category)


def _coerce_llm_judgment(
    rule_name: str, result: dict
) -> tuple[bool, str, str]:
    if "content" in result and "is_violation" not in result:
        content_text = str(result.get("content", ""))
        if any(kw in content_text for kw in ["无法", "不能", "拒绝", "无法为你提供", "抱歉"]):
            return True, "高", "LLM 拒绝分析该内容，可能触发安全策略"

    if not isinstance(result, dict) or "is_violation" not in result:
        logger.warning(f"[思政红线检测] 规则 {rule_name} LLM 返回格式异常: {result}")
        return False, "低", "LLM 返回格式异常"

    is_violation = result.get("is_violation", False)
    if not isinstance(is_violation, bool):
        is_violation = False

    confidence = result.get("confidence", "低")
    if not isinstance(confidence, str) or confidence not in ("高", "中", "低"):
        confidence = "低"

    evidence = result.get("evidence", "无判定依据")
    if not isinstance(evidence, str):
        evidence = "无判定依据"

    return is_violation, confidence, evidence


async def _call_llm(system_prompt: str, user_message: str, rule_name: str) -> dict:
    async with _get_semaphore():
        try:
            return await llm_client.call_llm(
                user_message=user_message, system_prompt=system_prompt
            )
        except Exception as e:
            logger.error(f"[思政红线检测] 规则 {rule_name} LLM 调用失败: {e}")
            return {"_error": str(e)}


async def _judge_llm_stance(
    rule: RedlineRule, target: Slice, by_category: dict[str, list[str]], sensitivity: str
) -> tuple[bool, str, str]:
    system_prompt = prompts.load_stance_system_prompt()
    user_prompt = prompts.build_stance_user_prompt(rule, target, by_category, sensitivity)
    result = await _call_llm(system_prompt, user_prompt, rule.name)
    if "_error" in result:
        return False, "低", f"LLM 调用失败：{result['_error']}"
    return _coerce_llm_judgment(rule.name, result)


async def _judge_llm_context(
    rule: RedlineRule,
    target: Slice,
    prev_slices: list[Slice],
    next_slices: list[Slice],
    by_category: dict[str, list[str]],
    sensitivity: str,
) -> tuple[bool, str, str]:
    system_prompt = prompts.load_context_system_prompt()
    user_prompt = prompts.build_context_user_prompt(
        rule, target, prev_slices, next_slices, by_category, sensitivity
    )
    result = await _call_llm(system_prompt, user_prompt, rule.name)
    if "_error" in result:
        return False, "低", f"LLM 调用失败：{result['_error']}"
    return _coerce_llm_judgment(rule.name, result)


def _validate_request(body: RedlineCheckRequest) -> None:
    if not body.segments:
        raise BadRequestException("segments 不能为空")
    if len(body.segments) > settings.business_limits.max_segments:
        raise BadRequestException(
            f"segments 数量不能超过 {settings.business_limits.max_segments}"
        )
    if body.window_seconds > settings.business_limits.max_window_seconds:
        raise BadRequestException(
            f"window_seconds 不能超过 {settings.business_limits.max_window_seconds}"
        )
    for i, seg in enumerate(body.segments):
        if not seg.text.strip():
            raise BadRequestException(f"segment[{i}] 文本不能为空")
        if len(seg.text) > settings.business_limits.max_segment_text_length_short:
            raise BadRequestException(
                f"segment[{i}] 文本长度 {len(seg.text)} 超过限制 "
                f"{settings.business_limits.max_segment_text_length_short}"
            )
        try:
            start = float(seg.start_time)
            end = float(seg.end_time)
            if start < 0 or end < 0:
                raise BadRequestException(f"segment[{i}] 时间不能为负数")
            if start >= end:
                raise BadRequestException(f"segment[{i}] start_time 必须小于 end_time")
        except (ValueError, TypeError):
            raise BadRequestException(f"segment[{i}] 时间格式错误")


async def run_redline_check(body: RedlineCheckRequest) -> RedlineCheckResponse:
    llm_client.reset_usage()
    request_id = get_request_id()

    _validate_request(body)

    rules = rule_filter.get_enabled_rules()
    if not rules:
        return RedlineCheckResponse(request_id=request_id, hits=[], usage=UsageInfo())

    slices = slicing.slice_segments(body.segments, body.window_seconds)
    if not slices:
        return RedlineCheckResponse(request_id=request_id, hits=[], usage=UsageInfo())

    blacklist = blacklist_filter.get_data()
    scan_results: list[tuple[list[RedlineKeywordHit], dict[str, list[str]]]] = [
        _scan_slice(sl, blacklist) for sl in slices
    ]

    context_n = max(0, settings.ideology_redline_context_window_segments)
    pending: list[tuple[int, RedlineRule, asyncio.Task | None]] = []
    direct_hits: list[RedlineRuleHit] = []

    async def _spawn_llm_task(coro) -> asyncio.Task:
        return asyncio.create_task(coro)

    for idx, sl in enumerate(slices):
        _, by_category = scan_results[idx]
        if not by_category:
            continue
        hit_categories = set(by_category.keys())
        for rule in rules:
            required = set(rule.category_names)
            if not required or not required.issubset(hit_categories):
                continue

            mode = rule.judgment_mode
            if mode == RedlineJudgmentMode.rule_direct:
                is_v, conf, evi = _judge_rule_direct(rule, by_category)
                direct_hits.append(
                    _build_hit(rule, sl, by_category, is_v, conf, evi)
                )
            elif mode == RedlineJudgmentMode.llm_stance:
                task = await _spawn_llm_task(
                    _judge_llm_stance(rule, sl, by_category, body.sensitivity)
                )
                pending.append((idx, rule, task))
            elif mode == RedlineJudgmentMode.llm_context:
                prev_slices = slices[max(0, idx - context_n) : idx]
                next_slices = slices[idx + 1 : idx + 1 + context_n]
                task = await _spawn_llm_task(
                    _judge_llm_context(
                        rule, sl, prev_slices, next_slices, by_category, body.sensitivity
                    )
                )
                pending.append((idx, rule, task))
            else:
                logger.warning(f"未知的 judgment_mode: {mode}，跳过规则 {rule.name}")

    llm_hits: list[RedlineRuleHit] = []
    if pending:
        results = await asyncio.gather(
            *(t for _, _, t in pending), return_exceptions=True
        )
        for (idx, rule, _), res in zip(pending, results):
            sl = slices[idx]
            _, by_category = scan_results[idx]
            if isinstance(res, Exception):
                logger.error(f"[思政红线检测] 规则 {rule.name} 任务异常: {res}")
                is_v, conf, evi = False, "低", f"研判失败: {res}"
            else:
                is_v, conf, evi = res
            llm_hits.append(_build_hit(rule, sl, by_category, is_v, conf, evi))

    all_hits = direct_hits + llm_hits
    all_hits.sort(key=lambda h: (float(h.start_time), h.rule_name))

    return RedlineCheckResponse(
        request_id=request_id,
        hits=all_hits,
        usage=UsageInfo(**llm_client.get_usage()),
    )


def _build_hit(
    rule: RedlineRule,
    sl: Slice,
    by_category: dict[str, list[str]],
    is_violation: bool,
    confidence: str,
    evidence: str,
) -> RedlineRuleHit:
    hit_categories = [c for c in rule.category_names if c in by_category]
    hit_keywords: list[RedlineKeywordHit] = []
    for cat_name in hit_categories:
        for kw in by_category.get(cat_name, []):
            hit_keywords.append(RedlineKeywordHit(category=cat_name, keyword=kw))
    return RedlineRuleHit(
        rule_id=rule.id,
        rule_name=rule.name,
        risk_level=rule.risk_level,
        business_scenario=rule.business_scenario,
        judgment_mode=rule.judgment_mode,
        start_time=str(sl.start_time),
        end_time=str(sl.end_time),
        text=sl.text,
        hit_categories=hit_categories,
        hit_keywords=hit_keywords,
        is_violation=is_violation,
        confidence=confidence,  # type: ignore[arg-type]
        evidence=evidence,
    )


def _validate_categories_exist(category_names: list[str]) -> None:
    if not category_names:
        raise BadRequestException("category_names 不能为空")
    blacklist = blacklist_filter.get_data()
    existing = {c.name for c in blacklist.categories}
    missing = [n for n in category_names if n not in existing]
    if missing:
        raise BadRequestException(f"以下实体库不存在：{', '.join(missing)}")


def list_rules(enabled: bool | None = None, risk_level: str | None = None) -> RedlineRuleData:
    return RedlineRuleData(rules=rule_filter.list_rules(enabled=enabled, risk_level=risk_level))


def get_rule(rule_id: str) -> RedlineRule:
    rule = rule_filter.get_rule(rule_id)
    if rule is None:
        raise NotFoundException(f"规则 '{rule_id}' 不存在")
    return rule


def create_rule(req: RedlineRuleCreateRequest) -> RedlineRule:
    if not req.name.strip():
        raise BadRequestException("规则名称不能为空")
    _validate_categories_exist(req.category_names)
    try:
        return rule_filter.create_rule(req)
    except ValueError as e:
        raise BadRequestException(str(e))


def update_rule(rule_id: str, req: RedlineRuleUpdateRequest) -> RedlineRule:
    if req.name is not None and not req.name.strip():
        raise BadRequestException("规则名称不能为空")
    if req.category_names is not None:
        _validate_categories_exist(req.category_names)
    try:
        return rule_filter.update_rule(rule_id, req)
    except KeyError as e:
        raise NotFoundException(str(e))
    except ValueError as e:
        raise BadRequestException(str(e))


def delete_rule(rule_id: str) -> None:
    try:
        rule_filter.delete_rule(rule_id)
    except KeyError as e:
        raise NotFoundException(str(e))


def set_enabled(rule_id: str, enabled: bool) -> RedlineRule:
    try:
        return rule_filter.set_enabled(rule_id, enabled)
    except KeyError as e:
        raise NotFoundException(str(e))


def reload() -> RedlineRuleData:
    return rule_filter.reload_from_source()
