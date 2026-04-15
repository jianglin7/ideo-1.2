import json
import re
from typing import Any, Dict, List


def build_part_lines(segments: List[Any], window_seconds: float = 240.0) -> List[str]:
    """按时间窗口合并短句"""
    lines = []
    current_text = ""
    current_start = None
    current_end = 0

    for seg in segments:
        start_time = getattr(seg, 'start_time', 0) if hasattr(seg, 'start_time') else seg.get('start_time', 0)
        end_time = getattr(seg, 'end_time', 0) if hasattr(seg, 'end_time') else seg.get('end_time', 0)
        text = getattr(seg, 'text', '') if hasattr(seg, 'text') else seg.get('text', '')

        # 转换为 float,添加异常处理
        try:
            start_time = float(start_time)
            end_time = float(end_time)
        except (ValueError, TypeError) as e:
            # 时间格式错误,跳过该片段
            continue

        # 验证时间有效性
        if start_time < 0 or end_time < 0 or start_time > end_time:
            continue

        if current_start is None:
            # 第一个片段
            current_start = start_time
            current_text = text
            current_end = end_time
        else:
            # 检查加入这个片段后是否会超过窗口
            new_end = end_time
            duration = new_end - current_start
            if duration > window_seconds:
                # 超过窗口，输出当前累积，开始新的
                # print(f"[合并] 片段{idx}: 超过窗口! 输出短句, 长度: {current_end - current_start:.2f}s")
                lines.append(f"{current_start}-{current_end}: {current_text}")
                current_start = start_time
                current_text = text
                current_end = end_time
            else:
                # 未超过，继续累积
                current_text += " " + text if current_text else text
                current_end = end_time

    # 剩余内容
    if current_text and current_start is not None:
        lines.append(current_text)
    return lines


def parse_json_relaxed(content: str) -> Any:
    """宽松解析 JSON"""
    content = content.strip()

    # 尝试提取 JSON 代码块
    json_match = re.search(r'```json\s*\n(.*?)\n```', content, re.DOTALL)
    if json_match:
        content = json_match.group(1)

    # 尝试解析
    try:
        return json.loads(content)
    except:
        # 尝试修复常见问题
        content = re.sub(r',\s*}', '}', content)
        content = re.sub(r',\s*]', ']', content)
        return json.loads(content)


def sum_two_usage(u1: Dict[str, int], u2: Dict[str, int]) -> Dict[str, int]:
    """合并两个 usage 字典"""
    return {
        "prompt_tokens": u1.get("prompt_tokens", 0) + u2.get("prompt_tokens", 0),
        "completion_tokens": u1.get("completion_tokens", 0) + u2.get("completion_tokens", 0),
        "total_tokens": u1.get("total_tokens", 0) + u2.get("total_tokens", 0)
    }


def sanitize_text_segments_simple(segments: List[Any]) -> List[Any]:
    """简单清理文本片段"""
    return [seg for seg in segments if getattr(seg, 'text', '') or seg.get('text', '')]
