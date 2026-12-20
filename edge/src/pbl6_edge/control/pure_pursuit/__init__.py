"""Pure pursuit and rate-limited differential wheel setpoints for simulation."""

from dataclasses import dataclass
from enum import Enum
from math import atan2, isfinite, sin
from typing import Optional

from ..path_geometry.coordinates import CoordinateSpace

FIELD_HEADING_GAIN = 1.05
FIELD_CURVE_SPEED_GAIN_M = 0.05
FIELD_CURVE_MIN_SPEED_FACTOR = 0.75
FIELD_REDUCED_SPEED_FACTOR = 0.80
FIELD_TURN_ASSIST_START_PER_M = 2.5
FIELD_TURN_ASSIST_FULL_PER_M = 4.0
FIELD_TURN_ASSIST_MIN_CONFIDENCE = 0.65
FIELD_TURN_ASSIST_FULL_CONFIDENCE = 0.69


class CommandState(str, Enum):
    FOLLOW = "FOLLOW"
    REDUCED_SPEED = "REDUCED_SPEED"
    STOP = "STOP"
    INVALID = "INVALID"
    FAULT = "FAULT"


@dataclass(frozen=True)
class MotionCommand:
    frame_id: int
    timestamp: float
    valid: bool
    command_state: CommandState
    target_linear_velocity: float = 0.0
    target_angular_velocity: float = 0.0
    target_left_wheel_velocity: float = 0.0
    target_right_wheel_velocity: float = 0.0
    target_curvature: Optional[float] = None
    lookahead_distance: Optional[float] = None
    confidence: float = 0.0
    stop_reason: Optional[str] = None


@dataclass(frozen=True)
class PursuitConfig:
    wheelbase_m: float = 0.130
    wheel_diameter_m: float = 0.065
    cruise_mps: float = 0.12
    max_linear_mps: float = 0.15
    max_angular_rps: float = 1.5
    max_wheel_mps: float = 0.19
    max_curvature_per_m: float = 12.0
    max_linear_accel: float = 0.35
    max_angular_accel: float = 4.0
    max_wheel_accel: float = 0.55
    reduced_speed_factor: float = 0.65

    def __post_init__(self):
        values = vars(self)
        if (not all(isfinite(value) and value > 0 for value in values.values())
                or self.cruise_mps > self.max_linear_mps or self.reduced_speed_factor > 1):
            raise ValueError("Invalid pursuit settings")

    def wheel_angular_velocity(self, tangential_mps):
        return 2 * tangential_mps / self.wheel_diameter_m


def pursuit_curvature(point):
    alpha = atan2(-point.right, point.forward)  # Positive rotation is left.
    return 2 * sin(alpha) / point.distance


def command(frame_id, timestamp, point, confidence, reduced, config, previous, dt, *, heading_error=None):
    if (point.coordinate_space != CoordinateSpace.GROUND_SPACE
            or not all(isfinite(v) for v in (point.right, point.forward, point.distance, confidence, dt))
            or min(point.distance, point.forward, dt, confidence) <= 0 or confidence > 1):
        return MotionCommand(frame_id, timestamp, False, CommandState.INVALID, stop_reason="invalid_target")
    curvature = pursuit_curvature(point)
    if heading_error is not None:
        if not isfinite(heading_error):
            return MotionCommand(frame_id, timestamp, False, CommandState.INVALID, stop_reason="invalid_heading")
        curvature += FIELD_HEADING_GAIN * sin(heading_error) / point.distance
    if not isfinite(curvature) or abs(curvature) > config.max_curvature_per_m:
        return MotionCommand(frame_id, timestamp, False, CommandState.STOP, stop_reason="curvature_limit")
    speed = config.cruise_mps * (confidence * config.reduced_speed_factor if reduced else 1)
    if heading_error is not None:
        # Slow gentle turns and uncertain observations. On a well-supported
        # tight curve, restore enough forward setpoint for the outer wheel to
        # use the reserved PWM headroom, while preserving the steering ratio.
        curve_factor = max(FIELD_CURVE_MIN_SPEED_FACTOR, 1 / (1 + FIELD_CURVE_SPEED_GAIN_M * abs(curvature)))
        speed_factor = min(curve_factor, FIELD_REDUCED_SPEED_FACTOR if reduced else 1.0)
        turn_assist = min(1.0, max(0.0, (abs(curvature) - FIELD_TURN_ASSIST_START_PER_M)
                                 / (FIELD_TURN_ASSIST_FULL_PER_M - FIELD_TURN_ASSIST_START_PER_M)))
        confidence_factor = min(1.0, max(0.0, (confidence - FIELD_TURN_ASSIST_MIN_CONFIDENCE)
                                        / (FIELD_TURN_ASSIST_FULL_CONFIDENCE - FIELD_TURN_ASSIST_MIN_CONFIDENCE)))
        speed_factor += (1.0 - speed_factor) * turn_assist * confidence_factor
        speed = config.cruise_mps * speed_factor
    omega = speed * curvature
    half = config.wheelbase_m / 2
    left, right = speed - omega * half, speed + omega * half
    scale = max(1, abs(omega) / config.max_angular_rps,
                max(abs(left), abs(right)) / config.max_wheel_mps)
    desired = (speed / scale, omega / scale, left / scale, right / scale)
    baseline = ((previous.target_linear_velocity, previous.target_angular_velocity,
                 previous.target_left_wheel_velocity, previous.target_right_wheel_velocity)
                if previous is not None else (0.0,) * 4)
    differences = tuple(target - old for target, old in zip(desired, baseline))
    limits = (config.max_linear_accel, config.max_angular_accel, config.max_wheel_accel, config.max_wheel_accel)
    fractions = [limit * dt / abs(change) for change, limit in zip(differences, limits) if change]
    fraction = min(fractions, default=1.0)
    fraction = min(fraction, 1.0)
    v, w, vl, vr = (old + change * fraction for old, change in zip(baseline, differences))
    state = CommandState.REDUCED_SPEED if reduced else CommandState.FOLLOW
    return MotionCommand(frame_id, timestamp, True, state, v, w, vl, vr,
                         w / v if v > 0 else None, point.distance, confidence)
