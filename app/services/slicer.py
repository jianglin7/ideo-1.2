from app.models.schemas import ASRSegment, Slice
from app.core.config import settings
from app.core.exceptions import BadRequestException


def _make_slice(bucket: list[ASRSegment]) -> Slice:
    return Slice(
        start_time=bucket[0].start_time,
        end_time=bucket[-1].end_time,
        text=" ".join(seg.text for seg in bucket),
    )


def slice_segments(segments: list[ASRSegment], window_seconds: int = 120) -> list[Slice]:
    """切片策略：
    - 单个 segment 时长 >= window_seconds，直接作为独立切片，不拆分
    - 短 segment 累积合并，直到累积时长 >= window_seconds 再输出
    - 无重叠，避免重复计算思政时长
    """
    if not segments:
        return []

    slices: list[Slice] = []
    bucket: list[ASRSegment] = []
    bucket_duration = 0.0

    for i, seg in enumerate(segments):
        try:
            start_time = float(seg.start_time)
            end_time = float(seg.end_time)
        except (ValueError, TypeError) as e:
            raise BadRequestException(f"segment[{i}] 时间格式错误: {e}")

        seg_duration = end_time - start_time

        if seg_duration >= window_seconds:
            # 长 segment：先刷出已积累的短 segment，再单独输出
            if bucket:
                slices.append(_make_slice(bucket))
                bucket = []
                bucket_duration = 0.0
            slices.append(Slice(
                start_time=seg.start_time,
                end_time=seg.end_time,
                text=seg.text,
            ))
        else:
            bucket.append(seg)
            bucket_duration += seg_duration
            if bucket_duration >= window_seconds:
                slices.append(_make_slice(bucket))
                bucket = []
                bucket_duration = 0.0

    if bucket:
        slices.append(_make_slice(bucket))

    return slices
