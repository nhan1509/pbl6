"""Find and validate foreground intervals without treating their area as a line."""

from dataclasses import dataclass
from math import ceil, hypot

import numpy as np

from .models import ScanlineResult, ScanlineState


@dataclass(frozen=True)
class Candidate:
    left: int
    right: int
    center: float
    observed: int
    quality: float
    score: float


def intervals(foreground):
    # Edges are inclusive pixel coordinates.
    changes = np.diff(np.r_[False, foreground, False].astype(np.int8))
    return list(zip(np.flatnonzero(changes == 1), np.flatnonzero(changes == -1) - 1))


def perpendicular_width_supported(mask, center_x, y, slope, expected):
    """Check both observed edges along the local normal to the stripe."""
    radius = ceil(1.5 * expected)
    offsets = np.arange(-radius, radius + 1)
    length = hypot(1.0, slope)
    xs = np.rint(center_x + offsets / length).astype(int)
    ys = np.rint(y - offsets * slope / length).astype(int)
    height, width = mask.shape
    inside = (xs >= 0) & (xs < width) & (ys >= 0) & (ys < height)
    foreground = np.zeros(offsets.size, dtype=bool)
    foreground[inside] = mask[ys[inside], xs[inside]] != 0
    probe = max(2, round(expected * 0.08))
    for left, right in intervals(foreground):
        if not left <= radius <= right:
            continue
        if left < probe or right + probe >= offsets.size:
            return False
        before, after = slice(left - probe, left), slice(right + 1, right + 1 + probe)
        measured = right - left + 1
        midpoint = (left + right) / 2 - radius
        return bool(inside[before].all() and inside[after].all()
                    and not foreground[before].any() and not foreground[after].any()
                    and 0.80 * expected <= measured <= 1.25 * expected
                    and abs(midpoint) <= 0.20 * expected)
    return False


def pivot_recovery_direction(scanlines, mask, expected, reference, *, degraded=False):
    """Return a turn direction only from a currently visible, oblique stripe."""
    rows = sorted(scanlines, key=lambda row: row.y, reverse=True)[:3]
    if mask is None or len(rows) != 3 or rows[0].state != ScanlineState.NORMAL_LINE or rows[0].quality < .75:
        return None
    width = mask.shape[1]
    runs = []
    for row in rows:
        band = mask[max(0, row.y - 1):row.y + 2]
        found = intervals(np.count_nonzero(band, axis=0) > band.shape[0] // 2)
        if len(found) != 1:
            return None
        runs.append(found[0])
    if any(left == 0 or right == width - 1 for left, right in runs[:2]):
        return None
    first, second, third = (sum(run) / 2 for run in runs)
    slope = (second - first) / (rows[1].y - rows[0].y)
    direction = 1 if slope > 0 else -1
    offset_reference = second if degraded else first
    if not .55 <= abs(slope) <= 1.7 or direction * (reference - offset_reference) < .20 * expected:
        return None
    projected = expected * hypot(1., slope)
    if degraded and rows[1].state == ScanlineState.NORMAL_LINE and rows[1].quality >= .75:
        # Two complete near-field widths plus the continuous observed edge
        # in the following row provide direction even if glare cuts the other edge.
        near_widths = [right - left + 1 for left, right in runs[:2]]
        third_width = runs[2][1] - runs[2][0] + 1
        if (all(.80 * projected <= value <= 1.25 * projected for value in near_widths)
                and .50 * projected <= third_width <= 1.25 * projected):
            for edge in (0, 1):
                observed = all(0 < run[edge] < width - 1 for run in runs)
                edge_slope = (runs[2][edge] - runs[1][edge]) / (rows[2].y - rows[1].y)
                if observed and abs(edge_slope - slope) <= .35:
                    return direction
    edge = 1 if direction > 0 else 0
    edge_slope = (runs[2][edge] - runs[1][edge]) / (rows[2].y - rows[1].y)
    if abs(edge_slope - slope) > .35:
        return None
    clipped = runs[2][0] == 0 or runs[2][1] == width - 1
    if clipped:
        if (direction > 0 and runs[2][1] == width - 1) or (direction < 0 and runs[2][0] == 0):
            return None
        third = runs[2][edge] - direction * (projected - 1) / 2
    if not perpendicular_width_supported(mask, second, rows[1].y, slope, expected):
        return None
    if not perpendicular_width_supported(mask, third, rows[2].y, slope, expected):
        return None
    return direction


def wide_context(profile, max_width, max_gap, predicted, config, interior_run=None):
    # Adaptive thresholding can leave only the edge strips of a wide dark crossing.
    # Check the underlying intensity profile solely for wide-region rejection.
    low, high = np.percentile(profile, (20, 96))
    if high - low < config.min_contrast:
        return False, False
    footprint = []
    for left, right in intervals(profile < (low + high) / 2):
        # An isolated gray border fragment outside a complete Otsu run must
        # not make that run appear wider when short gray gaps are joined.
        if (interior_run is not None and (left == 0 or right == len(profile) - 1)
                and (right < interior_run[0] or left > interior_run[1])):
            continue
        if footprint and left - footprint[-1][1] - 1 <= max_gap:
            footprint[-1] = (footprint[-1][0], right)
        else:
            footprint.append((left, right))
    wide = [(a, b) for a, b in footprint if b - a + 1 >= max_width]
    blocked = any(a <= predicted <= b or b - a + 1 >= len(profile) * config.wide_fraction
                  for a, b in wide)
    return bool(wide), blocked


def extract(y, mask, blurred, expected, predicted, previous, partial_width, has_prediction, config):
    width = mask.shape[1]
    half_band = config.scan_band // 2
    rows = slice(max(0, y - half_band), y + half_band + 1)
    band = mask[rows]
    profile = blurred[rows].mean(axis=0)
    runs = intervals(np.count_nonzero(band, axis=0) > band.shape[0] // 2)
    max_width = min(expected * config.width_max_factor, width * config.wide_fraction)
    max_gap = expected * config.gap_factor
    probe = max(3, round(expected * 0.12))
    interior_run = None
    if config.threshold_mode == "otsu" and len(runs) == 1:
        left, right = runs[0]
        if 0 < left <= right < width - 1 and expected * config.width_min_factor <= right - left + 1 < max_width:
            interior_run = (left, right)
    wide, blocks_path = wide_context(profile, max_width, max_gap, predicted, config, interior_run)
    if blocks_path:
        return ScanlineResult(y, ScanlineState.WIDE_REGION, wide_region_detected=True)
    candidates = []

    for index, (start, end) in enumerate(runs):
        left, right = int(start), int(end)
        # Explore contiguous groups of fragments as alternatives to each original interval.
        for next_index in range(index + 1, len(runs) + 1):
            observed = right - left + 1
            if observed >= max_width:
                wide = True
                blocks_path |= left <= predicted <= right or observed >= width * config.wide_fraction
                break
            clipped = left == 0 or right == width - 1
            if observed >= expected * config.width_min_factor:
                candidate = score_candidate(left, right, clipped, profile, probe, expected,
                                            predicted, previous, partial_width, has_prediction, config)
                if candidate is not None:
                    candidates.append(candidate)
            if next_index == len(runs) or runs[next_index][0] - right - 1 > max_gap:
                break
            right = int(runs[next_index][1])

    if blocks_path or not candidates:
        state = ScanlineState.WIDE_REGION if wide else ScanlineState.INVALID
        return ScanlineResult(y, state, candidate_count=len(candidates), wide_region_detected=wide)
    candidates.sort(key=lambda candidate: candidate.score, reverse=True)
    best = candidates[0]
    ambiguous = any(
        best.score - other.score <= config.ambiguity_margin and
        abs(best.center - other.center) > expected * 0.45
        for other in candidates[1:]
    )
    if ambiguous:
        return ScanlineResult(y, ScanlineState.AMBIGUOUS, candidate_count=len(candidates),
                              wide_region_detected=wide)
    state = ScanlineState.NORMAL_LINE if best.observed == 2 else ScanlineState.PARTIAL_LINE
    return ScanlineResult(y, state, best.left if best.left != 0 else None,
                          best.right if best.right != width - 1 else None, best.center,
                          best.right - best.left + 1 if best.observed == 2 else None,
                          best.quality, len(candidates), wide)


def score_candidate(left, right, clipped, profile, probe, expected,
                    predicted, previous, partial_width, has_prediction, config):
    frame_width = len(profile)
    observed = right - left + 1
    center = (left + right) / 2
    if clipped:
        if partial_width is None or observed >= partial_width:
            return None
        center = right - (partial_width - 1) / 2 if left == 0 else left + (partial_width - 1) / 2
        if not -frame_width / 4 <= center <= frame_width * 1.25:
            return None
    jump = abs(center - predicted) / frame_width
    if has_prediction and jump > config.shift_fraction:
        return None

    dark = float(np.median(profile[left:right + 1]))
    left_background = profile[max(0, left - probe):left]
    right_background = profile[right + 1:right + 1 + probe]
    contrast = min(float(np.mean(side)) - dark for side in (left_background, right_background)
                   if side.size)
    if contrast < config.min_contrast:
        return None

    fit = 0.65 if clipped else max(0.0, 1 - abs(observed - expected) / expected)
    separation = min(1.0, contrast / (config.min_contrast * 3))
    quality = (0.65 * separation + 0.35 * fit) * (0.65 if clipped else 1.0)
    continuity = max(0.0, 1 - jump / config.shift_fraction)
    temporal = (continuity if previous is None else
                max(0.0, 1 - abs(center - previous) / (frame_width * config.shift_fraction)))
    return Candidate(left, right, center, 1 if clipped else 2, quality,
                     0.56 * quality + 0.30 * continuity + 0.14 * temporal)
