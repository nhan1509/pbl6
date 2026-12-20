"""Find a lookahead point on a supported part of the fitted path."""

from dataclasses import dataclass, replace
from math import hypot, isfinite, sqrt

from numpy.polynomial import Polynomial

from ..path_geometry.coordinates import CoordinateSpace


@dataclass(frozen=True)
class LookaheadConfig:
    mode: str = "fixed"
    base_distance: float = 85.0
    min_distance: float = 35.0
    max_distance: float = 160.0
    speed_gain: float = 0.0
    curvature_gain: float = 0.0
    min_confidence: float = 0.45
    observation_aware: bool = False
    allow_extrapolation: bool = False
    smoothing_alpha: float = 1.0
    fixed_distance_m: float = 0.190

    def __post_init__(self):
        values = (self.base_distance, self.min_distance, self.max_distance,
                  self.speed_gain, self.curvature_gain, self.min_confidence,
                  self.smoothing_alpha, self.fixed_distance_m)
        if (self.mode not in ("fixed", "adaptive") or not all(isfinite(v) for v in values)
                or not 0 < self.min_distance <= self.base_distance <= self.max_distance
                or min(self.speed_gain, self.curvature_gain) < 0 or not 0 < self.min_confidence <= 1
                or not 0 < self.smoothing_alpha <= 1 or self.fixed_distance_m <= 0
                or self.allow_extrapolation):
            raise ValueError("Invalid lookahead settings")


@dataclass(frozen=True)
class LookaheadPoint:
    right: float
    forward: float
    distance: float
    image_xy: tuple[float, float]
    coordinate_space: CoordinateSpace


@dataclass(frozen=True)
class LookaheadDebug:
    mode: str
    base_distance: float
    desired_distance: float
    observed_radius_intervals: tuple[tuple[float, float], ...] = ()
    supported_forward_intervals: tuple[tuple[float, float], ...] = ()
    selected_distance: float | None = None
    actual_distance: float | None = None
    confidence: float = 0.0
    velocity_used: bool = False
    curvature_used: bool = False
    reject_reason: str | None = None
    fixed_reference_xy: tuple[float, float] | None = None
    target_support_rows: tuple[int, ...] = ()
    target_confidence: float | None = None


def _real_roots(poly):
    return sorted(float(root.real) for root in poly.roots()
                  if isfinite(root.real) and abs(root.imag) <= 1e-7)


def _intersection(radial_sq, lateral, scale, distance, intervals, transform, vision):
    roots = _real_roots(radial_sq - (distance / scale) ** 2)
    if not roots:
        return None, "NO_RADIUS_INTERSECTION"
    reason = "TARGET_BEHIND_ROBOT"
    width, height = vision.resolution
    for root in roots:
        if root <= 0:
            continue
        bracket = next(((lo, hi) for lo, hi in intervals if lo - 1e-10 <= root <= hi + 1e-10), None)
        if bracket is None:
            if reason != "OUTSIDE_IMAGE":
                reason = "OUTSIDE_OBSERVED_PATH"
            continue
        root = max(bracket[0], min(bracket[1], root))
        forward, right = root * scale, float(lateral(root))
        projected = transform.to_image(right, forward, vision.resolution, vision.reference_center_x)
        if projected is not None and 0 <= projected[0] < width and 0 <= projected[1] < height:
            return LookaheadPoint(right, forward, hypot(right, forward), projected, transform.space), None
        reason = "OUTSIDE_IMAGE"
    return None, reason


def _visible_support(intervals, lateral, scale, transform, vision):
    # On the metric path each projected image coordinate is a quotient of
    # polynomials. The image/horizon crossings partition visible segments exactly.
    y = Polynomial([0, scale])
    matrix = transform.inverse
    u, v, w = (row[0] * lateral + row[1] * y + row[2] for row in matrix)
    width, height = vision.resolution
    boundaries = sorted(root for poly in (w, u, v, u - width * w, v - height * w)
                        for root in _real_roots(poly))
    # Leave a small inward margin at observation/image boundaries (0.2 mm).
    margin = 0.0002 / scale
    for lo, hi in intervals:
        edges = [lo, *(root for root in boundaries if lo < root < hi), hi]
        for start, end in zip(edges, edges[1:]):
            if end <= start:
                continue
            middle = (start + end) / 2
            pixel = transform.to_image(float(lateral(middle)), middle * scale,
                                       vision.resolution, vision.reference_center_x)
            if pixel is not None and 0 <= pixel[0] < width and 0 <= pixel[1] < height:
                inset = min(margin, (end - start) / 4)
                yield start + inset, end - inset


def _closest_radius(distance, intervals):
    return min((max(lo, min(hi, distance)) for lo, hi in intervals),
               key=lambda value: (abs(value - distance), value))


def _continuous_spans(intervals):
    spans = []
    for lo, hi in sorted(intervals):
        if spans and lo == spans[-1][1]:
            spans[-1] = spans[-1][0], hi
        else:
            spans.append((lo, hi))
    return spans


def choose_lookahead(path, transform, vision, config, speed=None, previous_distance=None,
                     curvature_limit=float("inf")):
    distance = config.base_distance
    curvature = path.curvature_estimate
    metric = path.coordinate_space == CoordinateSpace.GROUND_SPACE
    curvature_valid = curvature is not None and isfinite(curvature) and abs(curvature) <= curvature_limit
    speed_valid = speed is not None and isfinite(speed) and (not metric or abs(speed) <= 2.0)
    use_curvature = config.mode == "adaptive" and curvature_valid and config.curvature_gain > 0
    use_speed = (config.mode == "adaptive" and speed_valid and config.speed_gain > 0
                 and (curvature_valid or not config.observation_aware))
    if config.mode == "adaptive":
        distance = (distance + (config.speed_gain * abs(speed) if use_speed else 0)) / (
            1 + (config.curvature_gain * abs(curvature) if use_curvature else 0))
        distance = max(config.min_distance, min(config.max_distance, distance))
    debug = LookaheadDebug(config.mode.upper(), config.base_distance, distance,
                           confidence=path.geometry_confidence if isfinite(path.geometry_confidence) else 0.0,
                           velocity_used=use_speed, curvature_used=use_curvature)
    if not transform.available(vision.resolution):
        return None, replace(debug, reject_reason="INVALID_CALIBRATION")
    if not path.lookahead_available:
        return None, replace(debug, reject_reason="INSUFFICIENT_SUPPORT")
    if not config.min_confidence <= path.geometry_confidence <= 1:
        return None, replace(debug, reject_reason="LOW_CONFIDENCE")
    if not path.polynomial_coefficients or not all(map(isfinite, path.polynomial_coefficients)):
        return None, replace(debug, reject_reason="INVALID_GEOMETRY")
    scale = config.max_distance
    intervals = tuple((max(0.0, lo) / scale, hi / scale) for lo, hi in path.support_intervals
                      if isfinite(lo) and isfinite(hi) and hi > max(0.0, lo))
    if not intervals:
        return None, replace(debug, reject_reason="TARGET_BEHIND_ROBOT" if path.support_intervals
                             else "INSUFFICIENT_SUPPORT")
    lateral = Polynomial(path.polynomial_coefficients)(Polynomial([0, scale]))
    radial_sq = (lateral / scale) ** 2 + Polynomial([0, 0, 1])
    selected = distance
    if config.observation_aware and metric:
        visible = tuple(_visible_support(_continuous_spans(intervals), lateral, scale, transform, vision))
        if not visible and config.mode == "adaptive":
            return None, replace(debug, reject_reason="OUTSIDE_IMAGE")
        extrema = _real_roots(radial_sq.deriv())
        usable, radii = [], []
        for lo, hi in visible:
            values = radial_sq([lo, hi, *(root for root in extrema if lo < root < hi)])
            nearest = max(config.min_distance, scale * sqrt(max(0.0, min(values))))
            farthest = min(config.max_distance, scale * sqrt(max(0.0, max(values))))
            if nearest <= farthest:
                radii.append((nearest, farthest))
                usable.append((lo, hi))
        debug = replace(debug, observed_radius_intervals=tuple(radii),
                        supported_forward_intervals=tuple((lo * scale, hi * scale) for lo, hi in usable))
        if config.mode == "adaptive":
            reference, _ = _intersection(radial_sq, lateral, scale, config.fixed_distance_m, intervals,
                                         transform, vision)
            if reference is not None:
                debug = replace(debug, fixed_reference_xy=reference.image_xy)
            if not radii:
                return None, replace(debug, reject_reason="NO_OBSERVED_RADIUS_INTERVAL")
            selected = _closest_radius(distance, radii)
            if previous_distance is not None and isfinite(previous_distance):
                filtered = config.smoothing_alpha * selected + (1 - config.smoothing_alpha) * previous_distance
                selected = _closest_radius(filtered, radii)
            intervals = usable
    point, rejection = _intersection(radial_sq, lateral, scale, selected, intervals, transform, vision)
    support_rows = ()
    if point is not None:
        bracket = next(((lo, hi) for lo, hi in path.support_intervals
                        if lo - 1e-10 <= point.forward <= hi + 1e-10), None)
        if bracket is None:
            return None, replace(debug, reject_reason="OUTSIDE_OBSERVED_PATH")
        if path.centerline_points:
            support_rows = tuple(p.row for p in path.centerline_points if p.forward in bracket)
            if len(support_rows) != 2:
                return None, replace(debug, reject_reason="INSUFFICIENT_SUPPORT")
    return point, replace(debug, selected_distance=selected if point else None,
                          actual_distance=point.distance if point else None, reject_reason=rejection,
                          target_support_rows=support_rows,
                          target_confidence=path.geometry_confidence if point else None)


def select_lookahead(path, transform, vision, config, speed=0.0):
    return choose_lookahead(path, transform, vision, config, speed)[0]
