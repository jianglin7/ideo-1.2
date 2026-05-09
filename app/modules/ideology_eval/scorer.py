from app.models.schemas import IdeologySliceResult, IdeologyScore, IdeologyScoringConfig

_QUALITY_MAP = {"高": 1.0, "中": 0.6, "低": 0.2}


def _merged_seconds(slices: list[IdeologySliceResult]) -> float:
    intervals = sorted((float(s.start_time), float(s.end_time)) for s in slices)
    if not intervals:
        return 0.0
    cur_start, cur_end = intervals[0]
    total = 0.0
    for start, end in intervals[1:]:
        if start <= cur_end:
            cur_end = max(cur_end, end)
        else:
            total += cur_end - cur_start
            cur_start, cur_end = start, end
    total += cur_end - cur_start
    return total


def compute_score(
    slices: list[IdeologySliceResult],
    total_seconds: float,
    cfg: IdeologyScoringConfig,
) -> IdeologyScore:
    ideology_slices = [s for s in slices if s.has_ideology]

    # D1: 时间密度（合并重叠窗口后计算）
    ideology_sec = _merged_seconds(ideology_slices)
    d1 = min(ideology_sec / cfg.density_baseline_sec, 1.0) * 100

    # D2: 融入质量（基于融合自然度）
    if ideology_slices:
        d2 = sum(_QUALITY_MAP.get(s.naturalness, 0.2) for s in ideology_slices) / len(ideology_slices) * 100
    else:
        d2 = 0.0

    # D3: 维度广度
    unique_dims = len({dim for s in ideology_slices for dim in s.dimensions})
    d3 = min(unique_dims / cfg.breadth_baseline_count, 1.0) * 100

    w_sum = cfg.weight_density + cfg.weight_quality + cfg.weight_breadth
    total = (d1 * cfg.weight_density + d2 * cfg.weight_quality + d3 * cfg.weight_breadth) / w_sum

    return IdeologyScore(d1_density=round(d1, 2), d2_quality=round(d2, 2), d3_breadth=round(d3, 2), total=round(total, 2))
