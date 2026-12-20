"""Synchronous BGR pipeline shared by live capture and offline analysis."""

from math import isfinite
from time import monotonic, perf_counter

import numpy as np

from .confidence import evaluate
from .line_tracker import LineTracker
from .models import CenterSource, DebugImages, ScanlineState, TrackingState, VisionResult
from .preprocessing import prepare
from .segmentation import segment
from .temporal_filter import OffsetFilter


class VisionPipeline:
    def __init__(self, settings, calibration, *, orientation_width=False):
        self.settings, self.calibration = settings, calibration
        self.tracker = LineTracker(settings, calibration, orientation_width=orientation_width)
        self.filter = OffsetFilter(settings.ema_alpha)
        self.frame_id = 0
        self.last_timestamp = None

    def reset_tracking(self):
        self.tracker.reset()
        self.filter.reset()

    def fault(self, reason):
        self.reset_tracking()
        self.last_timestamp = None
        self.frame_id += 1
        return self._result(monotonic(), TrackingState.CAMERA_FAULT, reason=reason)

    def process(self, image, timestamp=None, fps=None):
        started = perf_counter()
        self.frame_id += 1
        timestamp = monotonic() if timestamp is None else timestamp
        if not isfinite(timestamp) or timestamp < 0:
            self.reset_tracking()
            return self._result(monotonic(), TrackingState.LOST, reason="invalid_timestamp"), None
        if self.last_timestamp is not None:
            gap = timestamp - self.last_timestamp
            if gap <= 0:
                self.reset_tracking()
                return self._result(timestamp, TrackingState.LOST, reason="stale_frame"), None
            if gap > self.settings.max_frame_gap_s:
                self.reset_tracking()
        self.last_timestamp = timestamp

        expected = (*self.calibration.resolution[::-1], 3)
        if not isinstance(image, np.ndarray) or image.shape != expected or image.dtype != np.uint8:
            self.reset_tracking()
            return self._result(timestamp, TrackingState.LOST, reason="invalid_frame"), None
        grayscale, blurred = prepare(image, self.settings.gaussian_kernel)
        raw, clean = segment(blurred, self.settings)
        scanlines = self.tracker.scan(clean, blurred)
        estimate = self.tracker.estimate(scanlines)
        debug = DebugImages(image, grayscale, raw, clean)
        if estimate is None:
            self.reset_tracking()
            return self._result(timestamp, TrackingState.LOST, scanlines,
                                processing_ms=(perf_counter() - started) * 1000,
                                fps=fps, reason="insufficient_scanlines"), debug

        center = estimate.x
        confidence = evaluate(scanlines, center, self.tracker.previous_center,
                              self.calibration.resolution[0], self.settings)
        normal = sum(row.state == ScanlineState.NORMAL_LINE for row in scanlines)
        trusted = (self.tracker.has_local_support(estimate)
                   and normal / len(scanlines) >= self.settings.tracking_fraction
                   and confidence >= self.settings.tracking_confidence)
        state = TrackingState.TRACKING if trusted else TrackingState.DEGRADED
        self.tracker.remember(scanlines, center, trusted)
        offset = center - self.tracker.reference
        filtered = self.filter.update(offset)
        return self._result(timestamp, state, scanlines, center, offset, filtered, confidence,
                            (perf_counter() - started) * 1000, fps, estimate=estimate), debug

    def _result(self, timestamp, state, scanlines=(), center=None, offset=None, filtered=None,
                confidence=0.0, processing_ms=0.0, fps=None, reason=None, estimate=None):
        width = self.calibration.resolution[0]
        reference = self.tracker.reference
        # Algebraic sign is positive to image right. Pixels and mm are raw measurements.
        normalized = None if offset is None else max(-1.0, min(1.0, offset / (width / 2)))
        scale = self.calibration.pixel_to_mm
        mm = None if offset is None or scale is None else float(offset * scale)
        return VisionResult(
            self.frame_id, float(timestamp), self.calibration.resolution, center is not None,
            state, center, reference, offset, filtered, normalized, mm, confidence,
            sum(row.center_x is not None for row in scanlines), len(self.tracker.rows),
            any(row.wide_region_detected for row in scanlines), scanlines, processing_ms,
            fps if fps is not None and isfinite(fps) and fps >= 0 else None,
            self.tracker.evaluation_y, reason,
            center_source=estimate.source if estimate else None,
            interpolation_source_rows=estimate.interpolation_rows if estimate else (),
            nearest_valid_row=estimate.nearest_row if estimate else None,
            normal_scanline_count=sum(row.state == ScanlineState.NORMAL_LINE for row in scanlines),
            wide_region_count=sum(row.state == ScanlineState.WIDE_REGION for row in scanlines),
            ambiguous_count=sum(row.state == ScanlineState.AMBIGUOUS for row in scanlines),
        )
