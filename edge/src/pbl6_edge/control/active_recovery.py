"""Fresh Vision evidence and bounded path history for MCU-owned recovery."""

from collections import deque
from dataclasses import dataclass
import json
from math import isfinite
from pathlib import Path

import numpy as np

from .pure_pursuit import CommandState
from ..vision.models import ScanlineState, TrackingState


@dataclass(frozen=True)
class RecoveryConfig:
    version: int = 1
    enabled: bool = False
    strategy: str = "STRAIGHT_REVERSE_REAPPROACH"
    last_path_max_age_s: float = 1.0
    history_frames: int = 10
    history_capacity: int = 20
    minimum_direction_frames: int = 3
    direction_consensus: float = .70
    min_heading_rad: float = .45
    min_path_confidence: float = .60
    aligned_heading_rad: float = .25
    aligned_lateral_m: float = .025
    resume_heading_rad: float = .65
    resume_lateral_m: float = .035
    resume_min_confidence: float = .72
    marker_width_factor: float = 2.2
    wheel_diameter_mm: float = 65
    wheelbase_mm: float = 130
    pulses_per_turn: int = 20
    encoder_max_age_s: float = .35
    vision_max_age_s: float = .18

    def __post_init__(self):
        if (self.version != 1 or self.strategy not in ("REVERSE_THEN_ROTATE", "ADAPTIVE_PIVOT_FORWARD",
                                                         "STRAIGHT_REVERSE_REAPPROACH") or type(self.enabled) is not bool
                or not 3 <= self.minimum_direction_frames <= self.history_frames <= self.history_capacity <= 20
                or not .5 < self.direction_consensus <= 1 or not .5 <= self.min_path_confidence <= 1
                or not self.min_path_confidence <= self.resume_min_confidence <= 1
                or not self.aligned_heading_rad <= self.resume_heading_rad <= 1
                or not self.aligned_lateral_m <= self.resume_lateral_m <= .05
                or not all(isfinite(v) and v > 0 for v in (self.last_path_max_age_s, self.min_heading_rad,
                    self.aligned_heading_rad, self.aligned_lateral_m, self.marker_width_factor,
                    self.encoder_max_age_s, self.vision_max_age_s, self.wheel_diameter_mm,
                    self.wheelbase_mm, self.pulses_per_turn))):
            raise ValueError("Invalid active recovery configuration")

    @classmethod
    def load(cls, path: Path):
        return cls(**json.loads(path.read_text(encoding="utf-8")))


@dataclass(frozen=True)
class ValidPath:
    frame_id: int
    timestamp: float
    target: tuple[float, float]
    heading: float
    lateral_error_px: float | None
    curvature: float | None
    confidence: float
    pwm: tuple[int, int]
    encoder: tuple[int | None, int | None]
    vision_state: str = "TRACKING"
    marker_suspected: bool = False


class ActiveRecovery:
    """Select a direction only from recent TRACKING frames; the MCU owns motion."""

    def __init__(self, config):
        self.config = config
        self.history = deque(maxlen=config.history_capacity)

    @property
    def last(self):
        return self.history[-1] if self.history else None

    def clear(self):
        self.history.clear()

    def marker_suspected(self, mask, expected_width, *, grayscale=None, scanlines=()):
        if mask is None:
            return True
        foreground = mask != 0
        wide_limit = expected_width * self.config.marker_width_factor
        wide_rows = np.flatnonzero(np.count_nonzero(foreground, axis=1) >= wide_limit)
        if not wide_rows.size:
            return False
        # Preserve the marker guard unless a strongly contrasted, continuous
        # dark curve explains the wide Otsu region and the excess is shadow.
        if grayscale is None or grayscale.shape != mask.shape:
            return True
        normal = sorted((row for row in scanlines if row.state == ScanlineState.NORMAL_LINE
                         and row.left_edge is not None and row.right_edge is not None), key=lambda row: row.y)
        if len(normal) < 3:
            return True
        anchors = normal[-3:]
        row_step = anchors[-1].y - anchors[-2].y
        if row_step <= 0 or anchors[-2].y - anchors[-3].y != row_step or wide_rows[0] < anchors[-1].y - row_step:
            return True
        slopes = np.diff([row.center_x for row in anchors]) / row_step
        if min(abs(slopes)) < .55 or slopes[0] * slopes[1] <= 0:
            return True
        samples = np.concatenate([grayscale[row.y, row.left_edge + 3:row.right_edge - 2] for row in anchors])
        if not samples.size:
            return True
        dark_reference = float(np.percentile(samples, 90))
        dark_limit = min(70., dark_reference + 20.)
        if dark_limit < dark_reference + 15:
            return True
        dark = foreground & (grayscale <= dark_limit)
        if np.any(np.count_nonzero(dark, axis=1) >= wide_limit):
            return True
        for y in wide_rows:
            xs = np.flatnonzero(dark[y])
            if xs.size < expected_width * .6 or xs[-1] - xs[0] + 1 >= wide_limit:
                return True
            if xs.size / (xs[-1] - xs[0] + 1) < .85:
                return True
            predicted = anchors[-1].center_x + slopes[-1] * (y - anchors[-1].y)
            if abs((xs[0] + xs[-1]) / 2 - predicted) > expected_width * .55:
                return True
            excess = grayscale[y, foreground[y] & ~dark[y]]
            if not excess.size or np.percentile(excess, 25) < dark_reference + 25:
                return True
        return False

    def vision_code(self, vision, path, marker, *, expected_direction=None, tracking_decision=None):
        if marker:
            return 3, 0
        motion = path.command
        heading = path.geometry.heading_error_rad
        point = path.lookahead
        debug = path.lookahead_debug
        if (vision.tracking_state != TrackingState.TRACKING or not motion.valid or point is None
                or motion.command_state != CommandState.FOLLOW or motion.confidence < self.config.min_path_confidence
                or debug is None or debug.target_confidence is None
                or not self.config.min_path_confidence <= debug.target_confidence <= 1
                or heading is None or not isfinite(heading) or not isfinite(point.right)
                or not isfinite(point.forward) or point.forward <= 0):
            return 0, 0
        if expected_direction in (-1, 1) and heading * expected_direction <= -self.config.min_heading_rad:
            return 0, 0
        steer = 1 if motion.target_curvature is not None and motion.target_curvature > .5 else (
            -1 if motion.target_curvature is not None and motion.target_curvature < -.5 else 0)
        aligned = abs(heading) <= self.config.aligned_heading_rad and abs(point.right) <= self.config.aligned_lateral_m
        # A curved, observable path can be ready to track before the chassis
        # heading is parallel to the line. Require the normal FIELD planner's
        # current-frame approval and stronger evidence for this handover.
        if tracking_decision is not None and tracking_decision.state == "FOLLOW_LINE":
            aligned |= (all(pwm > 0 for pwm in tracking_decision.target_pwm)
                        and abs(heading) <= self.config.resume_heading_rad
                        and abs(point.right) <= self.config.resume_lateral_m
                        and motion.confidence >= self.config.resume_min_confidence
                        and debug.target_confidence >= self.config.resume_min_confidence
                        and len(set(debug.target_support_rows)) >= 2)
        return (2 if aligned else 1), steer

    def observe(self, vision, path, marker, now, pwm=(0, 0), encoder=None):
        while self.history and now - self.history[0].timestamp > self.config.last_path_max_age_s:
            self.history.popleft()
        if marker:
            self.clear()
            return
        if not 0 <= now - vision.timestamp_monotonic <= self.config.vision_max_age_s:
            return
        code, _ = self.vision_code(vision, path, marker)
        if code not in (1, 2):
            return
        if self.last is not None and vision.frame_id <= self.last.frame_id:
            return
        point = path.lookahead
        encoder = encoder or {}
        self.history.append(ValidPath(vision.frame_id, vision.timestamp_monotonic, (point.right, point.forward),
                                      path.geometry.heading_error_rad, path.geometry.lateral_error_px,
                                      path.geometry.curvature_estimate, path.command.confidence, pwm,
                                      (encoder.get("left_count"), encoder.get("right_count"))))

    def direction(self, now):
        recent = [item for item in self.history if 0 <= now - item.timestamp <= self.config.last_path_max_age_s]
        recent = recent[-self.config.history_frames:]
        votes = [1 if item.heading >= self.config.min_heading_rad else -1 if item.heading <= -self.config.min_heading_rad else 0
                 for item in recent]
        if len(votes) < self.config.minimum_direction_frames:
            return None
        for direction in (-1, 1):
            if votes.count(direction) >= self.config.minimum_direction_frames and votes.count(direction) / len(votes) >= self.config.direction_consensus:
                return direction
        return None

    def request_direction(self, vision, decision, marker, now, encoder_sample, telemetry_sample, *, path=None, dry_run=False):
        # A supported DEGRADED frame still has a short PWM lease. In a
        # confirmed tight turn, hand over before that lease can expire.
        early_curve = getattr(decision, "state", None) == "DEGRADED"
        if (vision.tracking_state not in (TrackingState.DEGRADED, TrackingState.LOST)
                and not (early_curve and vision.tracking_state == TrackingState.TRACKING)) or marker:
            return None, "VISION_OR_MARKER"
        if not early_curve and decision.stop_reason not in ("line_lost", "vision_unavailable", "lookahead_unavailable",
                                        "field_degraded_support", "field_tracking_required",
                                        "field_degraded_tracking_required", "field_degraded_timeout"):
            return None, "NOT_RECOVERABLE_STOP"
        if not 0 <= now - vision.timestamp_monotonic <= self.config.vision_max_age_s:
            return None, "STALE_VISION"
        if encoder_sample is None or telemetry_sample is None:
            return None, "ENCODER_PENDING"
        age, encoder = encoder_sample
        telemetry_age, telemetry = telemetry_sample
        if (not 0 <= now - age <= self.config.encoder_max_age_s or not 0 <= now - telemetry_age <= self.config.encoder_max_age_s
                or not encoder.get("left_valid") or not encoder.get("right_valid") or telemetry.get("fault") != "NONE"):
            return None, "ENCODER_OR_MCU_FAULT"
        if not dry_run and (not telemetry.get("armed") or telemetry.get("state") != "RUNNING"):
            return None, "NO_ACTIVE_TRIP"
        direction = self.direction(now)
        if early_curve and direction is not None:
            heading = path.geometry.heading_error_rad if path is not None else None
            if (heading is None or not isfinite(heading) or heading * direction < self.config.min_heading_rad
                    or not path.command.valid or path.lookahead is None):
                return None, "CURRENT_CURVE_UNCONFIRMED"
            confidence = path.lookahead_debug.target_confidence if path.lookahead_debug is not None else None
            if (confidence is None or not self.config.min_path_confidence <= confidence <= 1
                    or not isfinite(path.lookahead.right) or not isfinite(path.lookahead.forward)
                    or path.lookahead.forward <= 0):
                return None, "CURRENT_CURVE_UNCONFIRMED"
        return (direction, None) if direction else (None, "DIRECTION_UNCONFIRMED")
