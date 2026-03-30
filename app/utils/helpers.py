import json
import re
from typing import Any, Dict, List


def build_part_lines(segments: List[Any]) -> List[str]:
    """构建分片行"""
    lines = []
    for seg in segments:
        start_time = getattr(seg, 'start_time', 0) if hasattr(seg, 'start_time') else seg.get('start_time', 0)
        end_time = getattr(seg, 'end_time', 0) if hasattr(seg, 'end_time') else seg.get('end_time', 0)
        text = getattr(seg, 'text', '') if hasattr(seg, 'text') else seg.get('text', '')
        lines.append(f"{int(start_time)}-{int(end_time)}: {text}")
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
