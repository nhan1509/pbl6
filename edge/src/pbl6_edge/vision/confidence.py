from statistics import mean

from .models import ScanlineState


def evaluate(scanlines, center, previous, frame_width, config):
    accepted = [line for line in scanlines if line.center_x is not None]
    if not accepted:
        return 0.0
    total = len(scanlines)
    normal = sum(row.state == ScanlineState.NORMAL_LINE for row in accepted)
    support = (normal + 0.5 * (len(accepted) - normal)) / total
    separation_and_width = mean(row.quality for row in accepted)
    edges = (normal + len(accepted)) / (2 * len(accepted))
    shifts = [abs(a.center_x - b.center_x) for a, b in zip(accepted, accepted[1:])]
    continuity = 1 - min(1.0, mean(shifts) / (frame_width * config.shift_fraction)) if shifts else 0.0
    temporal = 0.75 if previous is None else max(
        0.0, 1 - abs(center - previous) / (frame_width * config.shift_fraction)
    )
    ambiguity = sum(row.state == ScanlineState.AMBIGUOUS or row.candidate_count > 1
                    for row in scanlines) / total
    score = (0.34 * support + 0.32 * separation_and_width + 0.12 * edges
             + 0.12 * continuity + 0.10 * temporal) * (1 - 0.28 * ambiguity)
    return max(0.0, min(1.0, score))
