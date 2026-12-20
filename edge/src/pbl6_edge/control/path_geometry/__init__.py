"""Fit a bounded polynomial to current-frame centerline observations."""

from dataclasses import dataclass, replace
from enum import Enum
from math import atan, hypot, isfinite
from typing import Optional

import numpy as np
from numpy.polynomial import Polynomial

from ...vision.models import ScanlineState, TrackingState
from .coordinates import CoordinateSpace, CoordinateTransform


class PathState(str, Enum):
    TRACKING = "TRACKING"
    DEGRADED = "DEGRADED"
    LOST = "LOST"
    FAULT = "FAULT"
    INVALID = "INVALID"


@dataclass(frozen=True)
class GeometryConfig:
    max_degree: int = 3
    min_confidence: float = 0.40
    normal_quality: float = 0.45
    partial_quality: float = 0.55
    max_gap_px: float = 50.0
    fit_error_px: float = 5.0
    fit_error_m: float = 0.025
    fit_noise_px: float = 0.75
    fit_noise_m: float = 0.00075
    max_curvature_px: float = 0.035
    max_curvature_m: float = 18.0

    def __post_init__(self):
        if (self.max_degree not in (1, 2, 3)
                or not all(0 < value <= 1 for value in
                           (self.min_confidence, self.normal_quality, self.partial_quality))
                or not all(isfinite(value) and value > 0 for value in
                           (self.max_gap_px, self.fit_error_px, self.fit_error_m,
                            self.max_curvature_px, self.max_curvature_m))):
            raise ValueError("Invalid geometry settings")
        if not (0 < self.fit_noise_px <= self.fit_error_px and 0 < self.fit_noise_m <= self.fit_error_m):
            raise ValueError("Fit noise thresholds must be within fit tolerance")


@dataclass(frozen=True)
class CenterlinePoint:
    row: int
    image_x: float
    right: float
    forward: float
    quality: float
    partial: bool


@dataclass(frozen=True)
class PathGeometry:
    frame_id: int
    timestamp: float
    path_state: PathState
    coordinate_space: CoordinateSpace
    centerline_points: tuple[CenterlinePoint, ...] = ()
    polynomial_coefficients: tuple[float, ...] = ()
    heading_error_rad: Optional[float] = None
    lateral_error_px: Optional[float] = None
    curvature_estimate: Optional[float] = None
    curvature_confidence: float = 0.0
    valid_point_count: int = 0
    geometry_confidence: float = 0.0
    lookahead_available: bool = False
    support_intervals: tuple[tuple[float, float], ...] = ()
    reference_forward: Optional[float] = None
    reason: Optional[str] = None
    diagnostic_reason: Optional[str] = None
    partial_observation_rows: tuple[int, ...] = ()
    normal_refit_used: bool = False


class PathEstimator:
    def __init__(self, config=GeometryConfig(), transform=None, *, normal_refit=False):
        self.config = config
        self.transform = transform or CoordinateTransform(CoordinateSpace.IMAGE_SPACE)
        self.normal_refit = normal_refit

    def observations(self, vision):
        width, height = vision.resolution
        points = {}
        for row in vision.scanline_results:
            if row.state not in (ScanlineState.NORMAL_LINE, ScanlineState.PARTIAL_LINE):
                continue
            partial = row.state == ScanlineState.PARTIAL_LINE
            quality = row.quality
            minimum = self.config.partial_quality if partial else self.config.normal_quality
            if (row.center_x is None or quality is None or not 0 <= row.center_x < width
                    or not 0 <= row.y < height or not minimum <= quality <= 1):
                continue
            mapped = self.transform.to_path(row.center_x, row.y, vision.resolution, vision.reference_center_x)
            if mapped is None or mapped[1] <= 0:
                continue
            point = CenterlinePoint(row.y, float(row.center_x), *mapped,
                                    quality * (0.6 if partial else 1), partial)
            if row.y not in points or points[row.y].quality < point.quality:
                points[row.y] = point
        return tuple(sorted(points.values(), key=lambda point: point.forward))

    def fit(self, points):
        forward = np.array([p.forward for p in points])
        right = np.array([p.right for p in points])
        weights = np.sqrt([p.quality for p in points])
        metric = self.transform.space == CoordinateSpace.GROUND_SPACE
        tolerance = self.config.fit_error_m if metric else self.config.fit_error_px
        noise = self.config.fit_noise_m if metric else self.config.fit_noise_px
        curvature_limit = self.config.max_curvature_m if metric else self.config.max_curvature_px
        normal_count = sum(not p.partial for p in points)
        degree = min(self.config.max_degree, normal_count - 2, len(np.unique(forward)) - 1)
        probe = np.linspace(forward[0], forward[-1], 33)
        best, best_error = None, float("inf")
        for order in range(1, max(1, degree) + 1):
            if len(np.unique(forward)) <= order:
                break
            polynomial = Polynomial.fit(forward, right, order, w=weights).convert()
            slope = polynomial.deriv()(probe)
            curvature = polynomial.deriv(2)(probe) / np.hypot(1, slope) ** 3
            error = float(np.sqrt(np.average((polynomial(forward) - right) ** 2, weights=weights**2)))
            if (error <= tolerance and np.isfinite(polynomial.coef).all()
                    and np.isfinite(curvature).all() and np.max(np.abs(curvature)) <= curvature_limit):
                if error < 0.8 * best_error:
                    best, best_error = polynomial, error
                if best_error <= noise:
                    break
        return best, min(1.0, best_error / tolerance)

    def estimate(self, vision, *, allow_normal_refit=True):
        base = (vision.frame_id, vision.timestamp_monotonic, self.transform.space)
        frame_id, timestamp, space = base
        if vision.tracking_state == TrackingState.CAMERA_FAULT:
            return PathGeometry(frame_id, timestamp, PathState.FAULT, space, reason="camera_fault")
        if not vision.line_valid or vision.tracking_state == TrackingState.LOST:
            return PathGeometry(frame_id, timestamp, PathState.LOST, space, reason="line_lost")
        if not self.transform.available(vision.resolution):
            return PathGeometry(frame_id, timestamp, PathState.INVALID, space, reason="calibration_unavailable")
        if vision.reference_center_x is None or not 0 <= vision.reference_center_x < vision.resolution[0]:
            return PathGeometry(frame_id, timestamp, PathState.INVALID, space, reason="invalid_reference")
        points = self.observations(vision)
        observed_rows = sorted({row.y for row in vision.scanline_results})
        adjacent_rows = set(zip(observed_rows, observed_rows[1:]))
        partial_rows = tuple(point.row for point in points if point.partial)
        path = self._estimate_points(vision, base, points, adjacent_rows)
        if (allow_normal_refit and self.normal_refit and space == CoordinateSpace.GROUND_SPACE and partial_rows
                and vision.tracking_state == TrackingState.TRACKING and path.curvature_estimate is not None):
            normal = self._normal_reference_component(points, adjacent_rows, vision.evaluation_y)
            if normal:
                candidate = self._estimate_points(vision, base, normal, adjacent_rows)
                if (candidate.path_state == PathState.TRACKING
                        and candidate.geometry_confidence >= path.geometry_confidence):
                    return replace(candidate, partial_observation_rows=partial_rows, normal_refit_used=True)
        return replace(path, partial_observation_rows=partial_rows) if partial_rows else path

    def _normal_reference_component(self, points, adjacent_rows, evaluation_y):
        components = []
        for point in (p for p in points if not p.partial):
            if not components:
                components.append([point])
                continue
            previous = components[-1][-1]
            if (tuple(sorted((previous.row, point.row))) in adjacent_rows
                    and abs(previous.row - point.row) <= self.config.max_gap_px):
                components[-1].append(point)
            else:
                components.append([point])
        return next((tuple(component) for component in components
                     if len(component) >= 4 and
                     min(component[0].row, component[-1].row) <= evaluation_y <=
                     max(component[0].row, component[-1].row)), ())

    def _estimate_points(self, vision, base, points, adjacent_rows):
        frame_id, timestamp, space = base
        details = {"centerline_points": points, "valid_point_count": len(points)}
        if len(points) < 2 or not any(not p.partial for p in points):
            return PathGeometry(frame_id, timestamp, PathState.LOST, space, **details,
                                reason="insufficient_observations")
        pairs = tuple((a, b) for a, b in zip(points, points[1:])
                      if 0 < abs(a.row - b.row) <= self.config.max_gap_px and a.forward < b.forward)
        intervals = tuple((a.forward, b.forward) for a, b in pairs
                          if tuple(sorted((a.row, b.row))) in adjacent_rows)
        polynomial, error = self.fit(points)
        confidence = min(vision.confidence or 0.0, sum(p.quality for p in points) / len(points),
                         0.5 + 0.5 * min(1.0, len(points) / 6)) * (1 - 0.35 * error)
        if polynomial is None or not intervals or not self.config.min_confidence <= confidence <= 1:
            diagnostic = ("INSUFFICIENT_SUPPORT" if not intervals else
                          "INVALID_GEOMETRY" if polynomial is None else "LOW_CONFIDENCE")
            return PathGeometry(frame_id, timestamp, PathState.LOST, space, **details,
                                reason="insufficient_fit_confidence", diagnostic_reason=diagnostic,
                                geometry_confidence=confidence)
        nearby = next(((a, b) for a, b in pairs if (a.forward, b.forward) in intervals
                       and min(a.row, b.row) <= vision.evaluation_y <= max(a.row, b.row)), None)
        closest = min(points, key=lambda p: abs(p.row - vision.evaluation_y))
        lateral = None
        forward = closest.forward
        if nearby:
            a, b = nearby
            fraction = (vision.evaluation_y - a.row) / (b.row - a.row)
            lateral = a.image_x + fraction * (b.image_x - a.image_x) - vision.reference_center_x
            forward = a.forward + fraction * (b.forward - a.forward)
        elif closest.row == vision.evaluation_y:
            lateral = closest.image_x - vision.reference_center_x
        slope = float(polynomial.deriv()(forward))
        curvature = None
        curvature_confidence = 0.0
        if nearby and sum(not p.partial for p in points) >= 4 and isfinite(slope):
            curvature = -float(polynomial.deriv(2)(forward)) / hypot(1, slope) ** 3
            curvature_confidence = confidence
        state = (PathState.TRACKING if nearby and vision.tracking_state == TrackingState.TRACKING
                 and not any(p.partial for p in points) else PathState.DEGRADED)
        return PathGeometry(frame_id, timestamp, state, space, **details,
                            polynomial_coefficients=tuple(map(float, polynomial.coef)),
                            heading_error_rad=-atan(slope), lateral_error_px=lateral,
                            curvature_estimate=curvature, curvature_confidence=curvature_confidence,
                            geometry_confidence=confidence, lookahead_available=True,
                            support_intervals=intervals, reference_forward=forward)
