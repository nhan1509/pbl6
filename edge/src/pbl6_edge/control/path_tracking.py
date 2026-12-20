"""Connect local VisionResult observations to simulated motion commands."""

import json
from dataclasses import dataclass, replace
from math import isfinite
from pathlib import Path
from typing import Optional

from ..vision.models import TrackingState
from .lookahead import LookaheadConfig, LookaheadDebug, LookaheadPoint, choose_lookahead
from .path_geometry import GeometryConfig, PathEstimator, PathGeometry, PathState
from .path_geometry.coordinates import CoordinateSpace, CoordinateTransform, GroundCalibration
from .pure_pursuit import CommandState, MotionCommand, PursuitConfig, command


@dataclass(frozen=True)
class TrackingOutput:
    geometry: PathGeometry
    lookahead: Optional[LookaheadPoint]
    command: MotionCommand
    lookahead_debug: Optional[LookaheadDebug] = None


class PathTracking:
    def __init__(self, estimator, lookahead, pursuit, max_age_s=0.25, nominal_period_s=1 / 30,
                 *, field_cornering=False):
        if not isfinite(max_age_s) or not 0 < nominal_period_s <= max_age_s:
            raise ValueError("Invalid timing settings")
        self.estimator = estimator
        self.lookahead = lookahead
        self.pursuit = pursuit
        self.field_cornering = field_cornering
        self.max_age_s = max_age_s
        self.nominal_period_s = nominal_period_s
        self.previous = None
        self.previous_radius = None
        self._transform = estimator.transform
        self.last_frame_id = self.last_timestamp = None

    def reset_motion(self):
        self.previous = None
        self.previous_radius = None

    def stop(self, path, reason, point=None, state=CommandState.STOP, debug=None):
        self.reset_motion()
        if debug is None:
            rejection = {
                "stale_frame": "STALE_FRAME",
                "calibration_unavailable": "INVALID_CALIBRATION",
                "metric_calibration_required": "INVALID_CALIBRATION",
                "invalid_reference": "INVALID_GEOMETRY",
                "insufficient_observations": "INSUFFICIENT_SUPPORT",
            }.get(reason, "NO_VALID_PATH")
            base = self.lookahead.base_distance
            debug = LookaheadDebug(self.lookahead.mode.upper(), base, base,
                                   confidence=path.geometry_confidence,
                                   reject_reason=path.diagnostic_reason or rejection)
        motion = MotionCommand(path.frame_id, path.timestamp, False, state,
                               lookahead_distance=point.distance if point and
                               point.coordinate_space == CoordinateSpace.GROUND_SPACE else None,
                               confidence=path.geometry_confidence, stop_reason=reason)
        return TrackingOutput(path, point, motion, debug)

    def update(self, vision, now, speed=None):
        transform = self.estimator.transform
        if transform is not self._transform:
            self.reset_motion()
            self._transform = transform
        space = transform.space
        if vision is None:
            path = PathGeometry(0, now if isfinite(now) else 0.0, PathState.INVALID, space,
                                reason="missing_vision")
            return self.stop(path, path.reason)
        timestamp = vision.timestamp_monotonic
        valid_time = timestamp is not None and isfinite(timestamp)
        age = now - timestamp if valid_time else float("inf")
        if (not isfinite(age) or age < 0 or age > self.max_age_s or timestamp < 0
                or vision.reason == "stale_frame"
                or (self.last_frame_id is not None and
                    (vision.frame_id <= self.last_frame_id or timestamp <= self.last_timestamp))):
            path = PathGeometry(vision.frame_id, timestamp if valid_time else 0.0,
                                PathState.INVALID, space, reason="stale_frame")
            return self.stop(path, path.reason)
        gap = self.nominal_period_s if self.last_timestamp is None else timestamp - self.last_timestamp
        self.last_frame_id, self.last_timestamp = vision.frame_id, timestamp
        if gap > self.max_age_s:
            self.reset_motion()
            gap = self.nominal_period_s
        path = self.estimator.estimate(vision)
        if vision.tracking_state in (TrackingState.LOST, TrackingState.CAMERA_FAULT) or path.reason:
            return self.stop(path, path.reason or "vision_unavailable")
        curvature_limit = (self.estimator.config.max_curvature_m if space == CoordinateSpace.GROUND_SPACE
                           else self.estimator.config.max_curvature_px)
        point, debug = choose_lookahead(path, transform, vision, self.lookahead,
                                       speed, self.previous_radius, curvature_limit)
        if point is None and path.normal_refit_used:
            path = self.estimator.estimate(vision, allow_normal_refit=False)
            point, debug = choose_lookahead(path, transform, vision, self.lookahead,
                                           speed, self.previous_radius, curvature_limit)
        if point is None:
            return self.stop(replace(path, lookahead_available=False), "lookahead_unavailable", debug=debug)
        if space == CoordinateSpace.IMAGE_SPACE:
            return self.stop(path, "metric_calibration_required", point,
                             debug=replace(debug, reject_reason="INVALID_CALIBRATION"))
        motion = command(path.frame_id, path.timestamp, point, path.geometry_confidence,
                         path.path_state == PathState.DEGRADED, self.pursuit, self.previous, gap,
                         heading_error=path.heading_error_rad if self.field_cornering else None)
        self.previous = motion if motion.valid else None
        self.previous_radius = point.distance if motion.valid else None
        if motion.stop_reason == "curvature_limit":
            debug = replace(debug, reject_reason="EXCESSIVE_CURVATURE")
        elif not motion.valid:
            debug = replace(debug, reject_reason="INVALID_GEOMETRY")
        return TrackingOutput(path, point, motion, debug)


def load_tracking(path: Path, profile: str, *, lookahead_mode=None, normal_refit=False, field_cornering=False,
                  ground_override=None):
    config = json.loads(path.read_text(encoding="utf-8"))
    if config["version"] != 1:
        raise ValueError("Unsupported Phase 3 config version")
    variant = config["profiles"][profile]
    space = CoordinateSpace(variant["space"])
    ground_settings = variant.get("ground") or {}
    ground = (GroundCalibration(**ground_settings)
              if ground_settings.get("calibration_valid") is True else None)
    if ground_override is not None:
        ground = ground_override
    transform = CoordinateTransform(space, ground)
    lookahead = LookaheadConfig(**variant["lookahead"])
    if lookahead_mode is not None:
        lookahead = replace(lookahead, mode=lookahead_mode,
                            base_distance=(lookahead.fixed_distance_m if lookahead_mode == "fixed"
                                           and lookahead.observation_aware else lookahead.base_distance))
    return PathTracking(PathEstimator(GeometryConfig(**config["geometry"]), transform, normal_refit=normal_refit),
                        lookahead, PursuitConfig(**config["pursuit"]),
                        field_cornering=field_cornering, **config["timing"])
