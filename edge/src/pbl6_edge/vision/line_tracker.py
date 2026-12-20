from statistics import median
from math import hypot

import numpy as np

from .models import CenterEstimate, CenterSource, ScanlineState
from .scanline import extract, perpendicular_width_supported


class LineTracker:
    def __init__(self, config, calibration, *, orientation_width=False):
        self.config = config
        self.calibration = calibration
        self.orientation_width = orientation_width
        width, height = calibration.resolution
        if not config.scan_top <= calibration.evaluation_row_fraction <= config.scan_bottom:
            raise ValueError("Evaluation row must be within the scanline band")
        self.rows = tuple(round(y) for y in np.linspace(
            config.scan_bottom * (height - 1), config.scan_top * (height - 1), config.scanlines
        ))
        if len(set(self.rows)) != len(self.rows):
            raise ValueError("Scanlines must occupy distinct pixel rows")
        self.reference = float(calibration.reference_center_fraction * width)
        self.evaluation_y = round(calibration.evaluation_row_fraction * (height - 1))
        self.reset()

    def reset(self):
        self.previous = {}
        self.previous_width = None
        self.previous_center = None

    def scan(self, mask, blurred):
        _, height = self.calibration.resolution
        results = []
        anchors = []
        for y in self.rows:
            expected = self.calibration.width_at(y / (height - 1))
            previous = self.previous.get(y)
            predicted = previous if previous is not None else self.reference
            if anchors:
                predicted = anchors[-1].center_x
                if len(anchors) >= 2:
                    first, last = anchors[-2:]
                    slope = (last.center_x - first.center_x) / (last.y - first.y)
                    predicted += slope * (y - last.y)
                if previous is not None:
                    predicted = 0.75 * predicted + 0.25 * previous
            partial_width = expected if self.calibration.geometry_verified else self.previous_width
            result = extract(y, mask, blurred, expected, predicted, previous, partial_width,
                             bool(anchors) or previous is not None, self.config)
            if (self.orientation_width and self.calibration.geometry_verified
                    and result.state == ScanlineState.WIDE_REGION and len(results) >= 2
                    and all(row.state == ScanlineState.NORMAL_LINE for row in results[-2:])):
                first, last = results[-2:]
                slope = (last.center_x - first.center_x) / (last.y - first.y)
                edge_slope_difference = abs((last.width_px - first.width_px) / (last.y - first.y))
                if 0.5 <= abs(slope) <= 1.6 and edge_slope_difference <= 0.5:
                    # A horizontal scan intersects an oblique stripe over its
                    # perpendicular width multiplied by sqrt(1 + slope^2).
                    projected = expected * hypot(1.0, slope)
                    local_center = last.center_x + slope * (y - last.y)
                    candidate = extract(y, mask, blurred, projected, local_center, None, None,
                                        True, self.config)
                    if (candidate.state == ScanlineState.NORMAL_LINE and candidate.candidate_count == 1
                            and not candidate.wide_region_detected
                            and 0.80 * projected <= candidate.width_px <= 1.25 * projected
                            and abs(candidate.center_x - local_center) <= 0.20 * expected
                            and perpendicular_width_supported(mask, candidate.center_x, y, slope, expected)):
                        result = candidate
            results.append(result)
            if result.state == ScanlineState.NORMAL_LINE and result.center_x is not None:
                anchors.append(result)
        return tuple(results)

    def estimate(self, scanlines):
        normal = sorted((row for row in scanlines if row.state == ScanlineState.NORMAL_LINE
                         and row.center_x is not None), key=lambda row: row.y)
        partial = [row for row in scanlines if row.state == ScanlineState.PARTIAL_LINE
                   and row.center_x is not None]
        if len(normal) + len(partial) < self.config.min_normal_rows:
            return None
        nearest = min(normal or partial, key=lambda row: (abs(row.y - self.evaluation_y), -row.y))
        if not normal:
            return CenterEstimate(nearest.center_x, CenterSource.NEAREST_PARTIAL, nearest.y)
        if nearest.y == self.evaluation_y:
            return CenterEstimate(nearest.center_x, CenterSource.NORMAL_AT_REFERENCE, nearest.y)
        for above, below in zip(normal, normal[1:]):
            if above.y < self.evaluation_y < below.y:
                fraction = (self.evaluation_y - above.y) / (below.y - above.y)
                x = above.center_x + fraction * (below.center_x - above.center_x)
                return CenterEstimate(x, CenterSource.INTERPOLATED_NORMAL, nearest.y, (above.y, below.y))
        # Outside the measured span, reuse only the nearest observation of this frame.
        return CenterEstimate(nearest.center_x, CenterSource.NEAREST_NORMAL, nearest.y)

    def remember(self, scanlines, center, trusted_width):
        normal = [row for row in scanlines if row.state == ScanlineState.NORMAL_LINE]
        self.previous = {row.y: row.center_x for row in normal}
        self.previous_center = center
        if trusted_width and normal:
            self.previous_width = median(row.width_px for row in normal)

    def has_local_support(self, estimate):
        if estimate.source == CenterSource.NORMAL_AT_REFERENCE:
            return True
        if estimate.source == CenterSource.INTERPOLATED_NORMAL:
            above, below = estimate.interpolation_rows
            return self.rows.index(above) - self.rows.index(below) == 1
        return False
