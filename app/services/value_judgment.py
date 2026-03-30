import asyncio
import json
import logging
import re
import difflib
from typing import Any, Dict, List, Tuple
import time
from contextlib import contextmanager

from app.models.entities import ValueJudgmentRequestObject
from app.services.prompts import load_prompt
from app.utils.helpers import (
    build_part_lines, parse_json_relaxed, sum_two_usage, sanitize_text_segments_simple
)
from app.services.llm_executor import chat_raw

@contextmanager
def StageTimer(stage_name: str):
    """用于统计代码块执行时间的上下文管理器"""
    start_time = time.perf_counter()
    log.info(f"▶️ [开始] {stage_name} ...")
    try:
        yield
    finally:
        elapsed = time.perf_counter() - start_time
        log.info(f"⏹️ [结束] {stage_name} | 耗时: {elapsed:.4f}s")

try:
    from app.core.logging import get_logger
    log = get_logger(__name__)
    log.setLevel(logging.INFO)
except Exception:
    log = logging.getLogger("app.services.usecases.value_judgment")

# 文件名配置
VALUE_JUDGMENT_PROMPT_FILE = "value_judgment.md"
NORMAL_SUMMARY_TPL = "检测内容未出现思政异常、拜金主义、道德伦理异常、批判性思维异常及学术规范异常等价值观问题，整体价值导向正常。"
_TIME_RE = re.compile(r"^\d+-\d+$")

# 批量复检 Prompt
REVIEW_SYS = """
### Role
你是一名资深高校教学督导。任务是对初检标记为"价值观异常"的课堂片段进行**二次复核**。
**核心任务**：结合上下文判断是否违规。**严禁修改异常类型**。

### Input
JSON数组，含 `id`, `target_text`, `context`, `initial_reason`。

### Rules (Type 1-5)
1.思政 2.拜金 3.道德 4.批判性思维 5.学术规范

### Output
JSON数组，顺序与输入一致：
[
    {
        "id": 0,
        "is_violation": true,
        "reasoning": "老师主观赞同了拜金主义。"
    },
    {
        "id": 1,
        "is_violation": false, 
        "reasoning": "引用反面观点进行批判，正常教学。"
    }
]
""".strip()

# 总结生成 Prompt
SUMMARY_SYS = """
### Role
你是一名教学质量分析专家。
### Task
根据提供的"已确认违规"的课堂片段列表，写一段简明扼要的**课堂价值观异常总结**。
### Rules
1. 概括主要涉及了哪些类型的异常（如思政、拜金等）。
2. 简述具体表现。
3. 如果列表为空，返回"无异常"。
4. 字数控制在100字左右，禁止在总结中标注字数。
""".strip()


def _normalize_text(text: str) -> str:
    """归一化：去除标点、空白、特殊符号，仅保留汉字数字字母"""
    return re.sub(r'[^\w\u4e00-\u9fa5]+', '', text).lower()


def build_reference_sentences(all_segments: List[Any]) -> List[Dict[str, Any]]:
    """构建基准句子库"""
    references = []
    current_text = ""
    current_start = None
    current_end = 0
    
    for seg in all_segments:
        seg_text = getattr(seg, 'text', '') if hasattr(seg, 'text') else seg.get('text', '')
        try:
            start_time = float(getattr(seg, 'start_time', 0)) if hasattr(seg, 'start_time') else float(seg.get('start_time', 0))
            end_time = float(getattr(seg, 'end_time', 0)) if hasattr(seg, 'end_time') else float(seg.get('end_time', 0))
        except ValueError:
            continue

        if current_start is None:
            current_start = start_time

        current_text += seg_text
        current_end = end_time

        if seg_text.strip().endswith(("。", "？", ".", "?")):
            references.append({
                "start_time": int(current_start),
                "end_time": int(current_end),
                "text": current_text,
                "clean_text": _normalize_text(current_text)
            })
            current_text = ""
            current_start = None

    if current_text and current_start is not None:
        references.append({
            "start_time": int(current_start),
            "end_time": int(current_end),
            "text": current_text,
            "clean_text": _normalize_text(current_text)
        })
        
    return references


def fix_result_time_and_content(verified_items: List[Dict[str, Any]], all_segments: List[Any]) -> List[Dict[str, Any]]:
    """最终修复：将 LLM 判定结果映射回原始句子"""
    if not verified_items or not all_segments:
        return verified_items

    reference_db = build_reference_sentences(all_segments)
    corrected_results = []
    stats = {"success": 0, "fail": 0}

    for item in verified_items:
        llm_text = item.get("text", "")
        norm_llm_text = _normalize_text(llm_text)
        best_match = None
        best_ratio = 0.0

        # 第一轮：匹配原始分片
        for seg in all_segments:
            seg_text = getattr(seg, 'text', '') if hasattr(seg, 'text') else seg.get('text', '')
            try:
                start_time = int(float(getattr(seg, 'start_time', 0))) if hasattr(seg, 'start_time') else int(float(seg.get('start_time', 0)))
                end_time = int(float(getattr(seg, 'end_time', 0))) if hasattr(seg, 'end_time') else int(float(seg.get('end_time', 0)))
            except:
                continue

            seg_clean = _normalize_text(seg_text)
            if norm_llm_text == seg_clean:
                best_match = {"text": seg_text, "start_time": start_time, "end_time": end_time}
                best_ratio = 1.0
                break

        # 第二轮：匹配拼接句
        if best_ratio < 0.9:
            for ref in reference_db:
                if norm_llm_text in ref["clean_text"] and len(norm_llm_text) > 4:
                    best_match = ref
                    best_ratio = 1.0
                    break

        if best_match and best_ratio > 0.6:
            new_item = item.copy()
            new_item["text"] = best_match["text"]
            new_item["time"] = f"{best_match['start_time']}-{best_match['end_time']}"
            corrected_results.append(new_item)
            stats["success"] += 1
        else:
            corrected_results.append(item)
            stats["fail"] += 1

    log.info(f"[VJ Fix] 修复完成 | 成功: {stats['success']} | 失败: {stats['fail']}")
    return corrected_results


def split_into_6_parts(lst):
    """6等分逻辑"""
    n = len(lst)
    k, m = divmod(n, 6)
    result = []
    start = 0
    for i in range(6):
        end = start + k + (1 if i < m else 0)
        result.append(lst[start:end])
        start = end
    return result


async def _initial_check_part(*, system_prompt: str, part_lines: List[str], course_name: str) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """初检单个分片"""
    system_prompt = system_prompt.replace("{{course_name}}", course_name)
    user_prompt = "\n".join(part_lines) if part_lines else "空内容"

    log.debug(f"[初检请求] 课程: {course_name}, 行数: {len(part_lines)}")
    log.debug(f"[初检内容]\n{user_prompt[:200]}...")

    content, usage = await chat_raw(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        max_tokens=3072,
        temperature=0.0
    )

    log.debug(f"[初检响应] tokens: {usage}")
    log.info(f"[初检原始结果] 类型: {type(content)}, 长度: {len(str(content)) if content else 0}")
    log.info(f"[初检原始内容]\n{content}")

    try:
        data = parse_json_relaxed(content)
    except Exception as e:
        log.error(f"[初检解析失败] {e}, 原始内容: {content}")
        return [], usage

    candidates = []
    if isinstance(data, list):
        # LLM returned array directly - convert to candidates
        for item in data:
            if isinstance(item, dict):
                text = item.get("text", "").strip()
                tm = item.get("time", "").strip()
                reason = item.get("reason", "").strip()
                if text and _TIME_RE.match(tm):
                    candidates.append({
                        "text": text,
                        "time": tm,
                        "initial_type": item.get("abnormal_type", 1),
                        "initial_reason": reason
                    })
    elif isinstance(data, dict):
        # 处理直接的 abnormal_type 格式
        if "abnormal_type" in data and "content" in data:
            t_id = int(data.get("abnormal_type", 0))
            for c in data.get("content", []):
                text = c.get("text", "").strip()
                tm = c.get("time", "").strip()
                reason = c.get("reason", "").strip()
                if text and _TIME_RE.match(tm):
                    candidates.append({
                        "text": text,
                        "time": tm,
                        "initial_type": t_id,
                        "initial_reason": reason
                    })
        # 处理嵌套的 result 格式
        result_data = data.get("result", data)
        if isinstance(result_data, dict) and result_data.get("abnormal"):
            for item in result_data.get("info", []):
                t_id = int(item.get("abnormal_type", 0))
                for c in item.get("content", []):
                    text = c.get("text", "").strip()
                    tm = c.get("time", "").strip()
                    reason = c.get("reason", "").strip()
                    if text and _TIME_RE.match(tm):
                        candidates.append({
                            "text": text,
                            "time": tm,
                            "initial_type": t_id,
                            "initial_reason": reason
                        })

    log.info(f"[初检完成] 发现 {len(candidates)} 条疑似异常")
    return candidates, usage


async def _batch_review_all(candidates: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """批量复检"""
    if not candidates:
        return [], {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

    batch_inputs = []
    task_map = {}

    for idx, item in enumerate(candidates):
        batch_inputs.append({
            "id": idx,
            "target_text": item["text"],
            "context": f"目标:{item['text']}",
            "initial_reason": f"Type:{item['initial_type']}, Reason:{item['initial_reason']}"
        })
        task_map[idx] = item

    verified_results = []
    total_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

    BATCH_SIZE = 15
    for i in range(0, len(batch_inputs), BATCH_SIZE):
        chunk = batch_inputs[i:i + BATCH_SIZE]
        
        try:
            review_content, usage = await chat_raw(
                system_prompt=REVIEW_SYS,
                user_prompt=json.dumps(chunk, ensure_ascii=False),
                max_tokens=2048,
                temperature=0.0
            )
            total_usage = sum_two_usage(total_usage, usage)
            
            chunk_res = parse_json_relaxed(review_content)
            if isinstance(chunk_res, dict):
                chunk_res = [chunk_res]
            if not isinstance(chunk_res, list):
                chunk_res = []
            
            result_map = {r["id"]: r for r in chunk_res if isinstance(r, dict) and "id" in r}
            
            for task in chunk:
                t_id = task["id"]
                original_item = task_map[t_id]
                llm_res = result_map.get(t_id)
                
                is_violation = True
                final_reason = original_item["initial_reason"]
                
                if llm_res:
                    is_violation = llm_res.get("is_violation", False)
                    if llm_res.get("reasoning"):
                        final_reason = llm_res.get("reasoning")

                if is_violation:
                    verified_results.append({
                        "text": original_item["text"],
                        "time": original_item["time"],
                        "abnormal_type": original_item["initial_type"],
                        "reason": final_reason
                    })
        except Exception as e:
            log.error(f"[VJ] 复检批次异常: {e}")
            continue

    return verified_results, total_usage


async def _generate_final_summary(verified_items: List[Dict[str, Any]]) -> Tuple[str, Dict[str, int]]:
    """生成总结"""
    if not verified_items:
        return NORMAL_SUMMARY_TPL, {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

    summary_input = []
    for item in verified_items:
        summary_input.append(f"- [类型{item['abnormal_type']}] {item['text']}: {item['reason']}")

    user_prompt = "以下是检测到的课堂违规项，请生成总结：\n" + "\n".join(summary_input)

    try:
        content, usage = await chat_raw(
            system_prompt=SUMMARY_SYS,
            user_prompt=user_prompt,
            max_tokens=1024,
            temperature=0.1
        )
        return content.strip() if content else NORMAL_SUMMARY_TPL, usage
    except Exception as e:
        log.error(f"[生成总结] 异常: {e}")
        return NORMAL_SUMMARY_TPL, {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}


async def run_value_judgment_pipeline(req: ValueJudgmentRequestObject) -> Tuple[Dict[str, Any], Dict[str, int]]:
    """主流程"""
    if not req.textSegments:
        return (
            {"abnormal": False, "summary": NORMAL_SUMMARY_TPL, "info": []},
            {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        )
    
    # Stage 0: 数据预处理
    with StageTimer("Stage 0: 数据预处理"):
        system_prompt = load_prompt(VALUE_JUDGMENT_PROMPT_FILE)
        if not system_prompt:
            log.error(f"❌ 提示词加载失败: {VALUE_JUDGMENT_PROMPT_FILE}")
        else:
            log.info(f"✓ 提示词已加载: {VALUE_JUDGMENT_PROMPT_FILE}")
        new_textSegments = sanitize_text_segments_simple(req.textSegments)
        parts = split_into_6_parts(new_textSegments)

        initial_tasks = []
        course_name_str = req.course_name if (req.course_name and req.course_name.strip()) else "未知课程"

        for part in parts:
            lines = build_part_lines(part)
            initial_tasks.append(
                asyncio.create_task(_initial_check_part(system_prompt=system_prompt, part_lines=lines, course_name=course_name_str))
            )

    # Stage 1: 并发初检
    with StageTimer("Stage 1: 并发初检 (LLM)"):
        initial_results = await asyncio.gather(*initial_tasks)
        total_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        for _, u in initial_results:
            total_usage = sum_two_usage(total_usage, u)

    
    # Stage 2: 聚合去重
    with StageTimer("Stage 2: 聚合去重"):
        all_candidates = []
        seen_fingerprints = set()
        
        for candidates, _ in initial_results:
            for c in candidates:
                fp = (c["time"], c["text"])
                if fp not in seen_fingerprints:
                    seen_fingerprints.add(fp)
                    all_candidates.append(c)

        log.info(f"[VJ] 初检发现疑似异常: {len(all_candidates)} 条")

    # Stage 3: 全局复检
    with StageTimer(f"Stage 3: 全局复检 (LLM, {len(all_candidates)}条)"):
        verified_items, review_usage = await _batch_review_all(all_candidates)
        total_usage = sum_two_usage(total_usage, review_usage)
        log.info(f"[VJ] 复检后确认异常: {len(verified_items)} 条")

        if not verified_items:
            return {
                "abnormal": False,
                "summary": NORMAL_SUMMARY_TPL,
                "info": []
            }, total_usage

    # Stage 4: 最终回源修复
    with StageTimer("Stage 4: 最终回源修复 (Difflib)"):
        final_items = fix_result_time_and_content(verified_items, req.textSegments)

    # Stage 5: 生成总结
    with StageTimer("Stage 5: 生成总结 (LLM)"):
        final_summary, summary_usage = await _generate_final_summary(final_items)
        total_usage = sum_two_usage(total_usage, summary_usage)


    # Stage 6: 结果格式化
    with StageTimer("Stage 6: 结果格式化"):
        TYPE_NAME_MAP = {
            1: "思政异常",
            2: "拜金主义/物质至上类异常",
            3: "道德伦理异常",
            4: "批判性思维异常",
            5: "知识传递与学术规范异常"
        }
        
        type_buckets = {}
        for item in final_items:
            t_id = item["abnormal_type"]
            if t_id not in type_buckets:
                type_buckets[t_id] = []
            
            type_buckets[t_id].append({
                "text": item["text"],
                "time": item["time"],
                "reason": item["reason"]
            })

        final_info = []
        for t_id in sorted(type_buckets.keys()):
            sorted_content = sorted(type_buckets[t_id], key=lambda x: int(x["time"].split("-")[0]) if "-" in x["time"] else 0)
            type_name = TYPE_NAME_MAP.get(t_id, "未知类型异常")

            final_info.append({
                "abnormal_type": t_id,
                "description": f"检测到{type_name}，共{len(sorted_content)}处。", 
                "content": sorted_content
            })

        return {
            "abnormal": True,
            "summary": final_summary,
            "info": final_info
        }, total_usage
