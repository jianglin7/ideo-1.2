import asyncio
import json
import logging
import re
import difflib
from typing import Any, Dict, Iterator, List, Tuple
import time
from contextlib import contextmanager

from app.models.schemas import ValueJudgmentRequestObject
from app.core.config import settings
from app.shared.helpers import (
    build_part_lines, parse_json_relaxed, sum_two_usage, sanitize_text_segments_simple
)
from app.infra.llm.executor import chat_raw

@contextmanager
def StageTimer(stage_name: str) -> Iterator[None]:
    """用于统计代码块执行时间的上下文管理器（静默模式）"""
    try:
        yield
    finally:
        pass

try:
    from app.core.logging import get_logger
    log = get_logger(__name__)
    log.setLevel(logging.INFO)
except Exception:
    log = logging.getLogger("app.modules.value_judgment.pipeline")

NORMAL_SUMMARY_TPL = "检测内容未出现思政异常、拜金主义、道德伦理异常、批判性思维异常及学术规范异常等价值观问题，整体价值导向正常。"
_TIME_RE = re.compile(r"^\d+(\.\d+)?-\d+(\.\d+)?$")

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
                "start_time": current_start,
                "end_time": current_end,
                "text": current_text,
                "clean_text": _normalize_text(current_text)
            })
            current_text = ""
            current_start = None

    if current_text and current_start is not None:
        references.append({
            "start_time": current_start,
            "end_time": current_end,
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
                start_time = float(getattr(seg, 'start_time', 0)) if hasattr(seg, 'start_time') else float(seg.get('start_time', 0))
                end_time = float(getattr(seg, 'end_time', 0)) if hasattr(seg, 'end_time') else float(seg.get('end_time', 0))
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


def split_into_6_parts(lst: List[Any]) -> List[List[Any]]:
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


async def _initial_check_part(*, system_prompt: str, part_lines: List[str], course_name: str) -> Tuple[List[Dict[str, Any]], Dict[str, int], bool]:
    """初检单个分片
    返回: (candidates, usage, has_abnormal_field)
    has_abnormal_field: 是否包含abnormal字段（False表示缺少abnormal字段）
    """
    # 不再替换 system_prompt 中的课程名称,保持 system_prompt 不变以利用缓存

    # 从 part_lines 中提取时间和文本
    input_time = "0-0"
    input_text = ""
    texts_only = []
    for line in part_lines:
        match = re.match(r"^([\d.]+)-([\d.]+):\s*(.+)$", line)
        if match:
            input_time = f"{match.group(1)}-{match.group(2)}"
            input_text = match.group(3)
            texts_only.append(input_text)
        else:
            texts_only.append(line)

    # 在用户提示词中添加课程名称和内容
    context_header = f"课程名称: {course_name}\n\n以下是课堂教学内容片段，请按照规则进行价值观异常分析：\n\n"
    user_prompt = context_header + "\n".join(texts_only) if texts_only else "空内容"

    # log.debug(f"[初检请求] 课程: {course_name}, 行数: {len(part_lines)}")
    # log.info(f"[初检输入文本]\n{user_prompt}")

    try:
        content, usage = await chat_raw(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            max_tokens=3072,
            temperature=0.0
        )
    except Exception as e:
        log.error(f"[初检] LLM调用失败: {e}")
        return [], {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}, True

    # log.debug(f"[初检响应] tokens: {usage}")
    # log.info(f"[初检原始内容]\n{content}")
    # log.info(f"[初检原始内容长度] {len(content)} 字符")

    try:
        data = parse_json_relaxed(content)
    except Exception as e:
        log.error(f"[初检解析失败] {e}, 原始内容: {content}")
        # 如果LLM返回拒绝响应，返回无异常结果
        if "无法" in content or "不能" in content or "无法为你提供" in content:
            log.warning(f"[初检] LLM拒绝分析，返回无异常结果")
            return [], usage, True
        return [], usage, True

    candidates = []
    has_abnormal_field = False

    # 从输入短句提取时间和文本
    input_time = "0-0"
    input_text = ""
    if part_lines and len(part_lines) > 0:
        match = re.match(r"^([\d.]+)-([\d.]+):\s*(.+)$", part_lines[0])
        if match:
            input_time = f"{match.group(1)}-{match.group(2)}"
            input_text = match.group(3)

    # # 输出初检结果对应关系
    # print(f"\n[初检结果对应]")
    # print(f"  输入时间: {input_time}")
    # print(f"  输入文本: {input_text[:100]}...")
    # print(f"  LLM输出: {str(data)[:200]}...")
    # print()

    if isinstance(data, dict):
        result_data = data.get("result")
        if isinstance(result_data, dict) and "abnormal" in result_data:
            has_abnormal_field = True
            if result_data.get("abnormal"):
                for item in result_data.get("info", []):
                    t_id = int(item.get("abnormal_type", 0))
                    for c in item.get("content", []):
                        reason = c.get("reason", "").strip()
                        if reason:
                            candidates.append({
                                "text": input_text,
                                "time": input_time,
                                "initial_type": t_id,
                                "initial_reason": reason
                            })
        elif "abnormal_type" in data and "content" in data:
            has_abnormal_field = True
            t_id = int(data.get("abnormal_type", 0))
            for c in data.get("content", []):
                reason = c.get("reason", "").strip()
                if reason:
                    candidates.append({
                        "text": input_text,
                        "time": input_time,
                        "initial_type": t_id,
                        "initial_reason": reason
                    })
        else:
            # 检查是否是 LLM 拒绝响应（只有 content 字段，没有 result 或 abnormal_type）
            if "content" in data and "result" not in data and "abnormal_type" not in data:
                candidates.append({
                    "text": input_text,
                    "time": input_time,
                    "initial_type": 0,
                    "initial_reason": "LLM拒绝分析"
                })
                has_abnormal_field = False
            else:
                has_abnormal_field = False

    # log.info(f"[初检完成] 发现 {len(candidates)} 条疑似异常, has_abnormal_field={has_abnormal_field}")
    return candidates, usage, has_abnormal_field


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

    batch_size = max(1, settings.batch.value_judgment_review_batch_size)
    for i in range(0, len(batch_inputs), batch_size):
        chunk = batch_inputs[i:i + batch_size]
        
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
            temperature=0.0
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
        prompt_path = settings.value_judgment_prompt_path
        try:
            system_prompt = prompt_path.read_text(encoding="utf-8")
            if not system_prompt:
                log.error(f"❌ 提示词加载失败: {prompt_path}")
            else:
                log.info(f"✓ 提示词已加载: {prompt_path}")
        except Exception as e:
            system_prompt = ""
            log.error(f"❌ 提示词加载失败: {prompt_path}, {e}")

        new_textSegments = sanitize_text_segments_simple(req.textSegments)

        # 获取时间窗口参数，默认240秒
        window_seconds = getattr(req, 'window_seconds', 60.0)

        # 合并短句
        all_lines = build_part_lines(new_textSegments, window_seconds=window_seconds)
        log.info(f"[VJ] 合并后短句数: {len(all_lines)}")

        # 输出所有合并后的短句
        # print(f"\n========== 合并后的短句 ({len(all_lines)}条) ==========")
        # for idx, line in enumerate(all_lines):
        #     print(f"短句{idx}: {line}")
        # print("=" * 50 + "\n")

        course_name_str = req.course_name if (req.course_name and req.course_name.strip()) else "未知课程"

        # 创建初检任务
        initial_tasks = []
        for line in all_lines:
            initial_tasks.append(
                _initial_check_part(system_prompt=system_prompt, part_lines=[line], course_name=course_name_str)
            )

    # Stage 1: 批量并发初检 (LLM)
    with StageTimer("Stage 1: 批量并发初检 (LLM)"):
        total_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        initial_results = []

        # 批量执行，分批控制并发任务数
        batch_size = max(1, settings.batch.value_judgment_initial_batch_size)
        for i in range(0, len(initial_tasks), batch_size):
            batch = initial_tasks[i:i + batch_size]
            batch_results = await asyncio.gather(*batch)
            initial_results.extend(batch_results)

        for _, u, _ in initial_results:
            total_usage = sum_two_usage(total_usage, u)

    
    # Stage 2: 聚合去重
    with StageTimer("Stage 2: 聚合去重"):
        all_candidates = []
        seen_fingerprints = set()

        for candidates, _, has_abnormal_field in initial_results:
            # 如果缺少abnormal字段，将候选项作为异常0
            if not has_abnormal_field and candidates:
                for c in candidates:
                    all_candidates.append({
                        "text": c["text"],
                        "time": c["time"],
                        "initial_type": 0,
                        "initial_reason": "该内容涉嫌违反大模型使用规范，请核查是否存在敏感话题"
                    })
            else:
                # 包含abnormal字段的候选项进入复检
                for c in candidates:
                    fp = (c["time"], c["text"])
                    if fp not in seen_fingerprints:
                        seen_fingerprints.add(fp)
                        all_candidates.append(c)

        log.info(f"[VJ] 初检发现异常: {len(all_candidates)} 条")

    # Stage 3: 结果处理（移除复检）
    with StageTimer("Stage 3: 结果处理"):
        # 构建时间范围到合并文本的映射
        time_to_merged_text = {}
        for line in all_lines:
            match = re.match(r"^([\d.]+)-([\d.]+):\s*(.+)$", line)
            if match:
                start_str, end_str, text = match.groups()
                time_to_merged_text[f"{start_str}-{end_str}"] = text

        final_items = []
        for c in all_candidates:
            merged_text = time_to_merged_text.get(c["time"], c["text"])
            final_items.append({
                "text": merged_text,
                "time": c["time"],
                "abnormal_type": c["initial_type"],
                "reason": c["initial_reason"]
            })

        log.info(f"[VJ] 初检确认异常: {len(final_items)} 条")

        if not final_items:
            return {
                "abnormal": False,
                "info": []
            }, total_usage


    # Stage 6: 结果格式化
    with StageTimer("Stage 6: 结果格式化"):
        TYPE_NAME_MAP = {
            0: "LLM拒绝分析",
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

            # Parse time from "start-end" format to separate fields
            time_str = item["time"]
            start_time, end_time = "0", "0"
            if "-" in time_str:
                parts = time_str.split("-")
                start_time = parts[0]
                end_time = parts[1]

            type_buckets[t_id].append({
                "text": item["text"],
                "start_time": start_time,
                "end_time": end_time,
                "reason": item["reason"]
            })

        final_info = []
        for t_id in sorted(type_buckets.keys()):
            sorted_content = sorted(type_buckets[t_id], key=lambda x: x["start_time"])
            type_name = TYPE_NAME_MAP.get(t_id, "未知类型异常")

            final_info.append({
                "abnormal_type": t_id,
                "abnormal_type_name": type_name,
                "description": f"检测到{type_name}，共{len(sorted_content)}处。",
                "content": sorted_content
            })

        return {
            "abnormal": True,
            "info": final_info
        }, total_usage
