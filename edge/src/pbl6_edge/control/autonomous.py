"""Phase 6 PWM planning and a motor-free simulation of the output lease."""

from dataclasses import dataclass, replace
from math import isfinite

from ..communication.serial_service import (FIELD_PWM_LIMIT, LIFTED_PWM_LIMIT, SerialState,
                                             FIELD_PIVOT_REVERSE_PWM, FIELD_PIVOT_LEASE_S,
                                             FIELD_PIVOT_WINDOW_S)
from ..vision.models import TrackingState
from .path_geometry.coordinates import CoordinateSpace
from .pure_pursuit import CommandState
from .encoder_gate import FieldTrialEncoderGate


BASE_PWM = 190
MIN_ACTIVE_PWM = 170
LEASE_S = 0.2
MAX_AGE_S = 0.18
FIELD_DEGRADED_MAX_S = 0.070
FIELD_DEGRADED_EPISODE_S = 0.300
USB_TRIAL_DEGRADED_FRAME_S = 0.150
USB_TRIAL_DEGRADED_EPISODE_S = 0.800
FIELD_DEGRADED_CONFIDENCE = 0.65
FIELD_NEAR_CURVE_CONFIDENCE = 0.60
FIELD_NEAR_CURVE_ROW_QUALITY = 0.75
FIELD_NEAR_CURVE_HEADING_RAD = 0.55
FIELD_TRACKING_RECOVERY_FRAMES = 3
FIELD_CORNER_CONFIRM_FRAMES = 3
FIELD_CORNER_EXIT_FRAMES = 5
FIELD_CORNER_MIN_CURVATURE = 0.8
FIELD_CORNER_FALLBACK_MIN_HEADING_RAD = 0.55
FIELD_CORNER_FALLBACK_MIN_COMMAND_CURVATURE = 1.5
FIELD_CORNER_MIN_CONFIDENCE = 0.60
FIELD_CORNER_MIN_TARGET_SUPPORT = 2
FIELD_CORNER_FRAME_LEASE_S = 0.150
FIELD_CORNER_MAX_DEGRADED_S = 9.0
FIELD_CORNER_MAX_DEGRADED_DISTANCE_M = 0.85
FIELD_CORNER_MAX_TOTAL_S = 12.0
FIELD_CORNER_MAX_TOTAL_DISTANCE_M = 0.90
FIELD_CORNER_MAX_ENCODER_AGE_S = 0.35
STOP_PWM = (0, 0)


@dataclass(frozen=True)
class AutonomousDecision:
    state: str
    target_pwm: tuple[int, int] = STOP_PWM
    stop_reason: str | None = None
    raw_pwm: tuple[int, int] | None = None
    motion_valid_until: float | None = None
    pwm_mapping_mode: str | None = None
    pwm_mapping_scale: float | None = None


class AutonomousController:
    def __init__(self, nominal_setpoint_mps, *, min_confidence, base_pwm=BASE_PWM,
                 field=False, field_degraded_grace=False, field_pivot_recovery=False,
                 field_forward_corner=False, meters_per_encoder_pulse=None,
                 wheelbase_m=0.13, corner_radius_m=0.25, corner_target_turn_rad=3.141592653589793,
                 pwm_preview_mapper=None, pwm_field_mapper=None):
        pwm_limit = FIELD_PWM_LIMIT if field else LIFTED_PWM_LIMIT
        if (not isfinite(nominal_setpoint_mps) or nominal_setpoint_mps <= 0
                or not 0 < min_confidence <= 1 or not 0 < base_pwm <= pwm_limit):
            raise ValueError("Invalid autonomous planning configuration")
        self.nominal_setpoint_mps = nominal_setpoint_mps
        self.min_confidence = min_confidence
        self.base_pwm = base_pwm
        self.last_frame = None
        self.last_timestamp = None
        self.field = field
        if field and pwm_preview_mapper is not None:
            raise ValueError('PWM mapping preview is locked dry-run only')
        if pwm_field_mapper is not None and (not field or not field_degraded_grace or field_forward_corner or field_pivot_recovery):
            raise ValueError('FIELD PWM trial requires bounded degraded grace and excludes recovery')
        self.pwm_preview_mapper = pwm_preview_mapper
        self.pwm_field_mapper = pwm_field_mapper
        self.field_trial_encoder_gate = FieldTrialEncoderGate() if pwm_field_mapper is not None else None
        self.degraded_frame_s = USB_TRIAL_DEGRADED_FRAME_S if pwm_field_mapper is not None else FIELD_DEGRADED_MAX_S
        self.degraded_episode_s = USB_TRIAL_DEGRADED_EPISODE_S if pwm_field_mapper is not None else FIELD_DEGRADED_EPISODE_S
        self.pwm_limit = pwm_limit
        self.field_degraded_grace = field_degraded_grace
        self.field_pivot_recovery = field and field_degraded_grace and field_pivot_recovery
        if field_forward_corner and (not field or field_degraded_grace or field_pivot_recovery):
            raise ValueError("Forward-corner mode is FIELD-only and replaces degraded-grace/pivot modes")
        if field_forward_corner and (meters_per_encoder_pulse is None or not isfinite(meters_per_encoder_pulse)
                                     or meters_per_encoder_pulse <= 0):
            raise ValueError("Forward-corner mode requires a valid encoder distance calibration")
        if (not isfinite(wheelbase_m) or wheelbase_m <= 0 or not isfinite(corner_radius_m)
                or corner_radius_m <= wheelbase_m / 2 or not isfinite(corner_target_turn_rad)
                or not 0 < corner_target_turn_rad <= 2 * 3.141592653589793):
            raise ValueError("Invalid forward-corner geometry")
        self.field_forward_corner = field_forward_corner
        self.meters_per_encoder_pulse = meters_per_encoder_pulse
        self.wheelbase_m = wheelbase_m
        self.corner_radius_m = corner_radius_m
        self.corner_target_turn_rad = corner_target_turn_rad
        self._reset_field_tracking()
        self._reset_pivot()
        self._reset_forward_corner()
        self._last_forward_corner = None

    def plan(self, vision, path, now, serial_state, *, recovery_direction=None, encoder_sample=None, telemetry_sample=None,
             marker_suspected=False):
        if serial_state != SerialState.ARMED:
            if self._corner_direction is not None or self._corner_confirm_frames or self._corner_reject_reason:
                self._last_forward_corner = self._forward_corner_snapshot()
            self._reset_field_tracking()
            self._reset_pivot()
            self._reset_forward_corner()
        else:
            self._last_forward_corner = None
        decision = self._plan(vision, path, now, serial_state, recovery_direction,
                              encoder_sample=encoder_sample, telemetry_sample=telemetry_sample, marker_suspected=marker_suspected)
        supported_tracking = (self.pwm_field_mapper is not None and vision.tracking_state == TrackingState.TRACKING
                              and decision.target_pwm != STOP_PWM)
        expired = ((self._field_frame_deadline is not None and now >= self._field_frame_deadline)
                   or (not supported_tracking and self._field_deadline is not None and now >= self._field_deadline))
        if expired and (decision.target_pwm != STOP_PWM
                        or decision.stop_reason == "field_degraded_tracking_required"):
            decision = AutonomousDecision("STOPPED", stop_reason="field_degraded_timeout", raw_pwm=decision.raw_pwm)
        if decision.target_pwm == STOP_PWM:
            if self._pivot_deadline is not None:
                self._pivot_failed = True
            self._reset_field_tracking()
            if self._corner_direction is not None or self._corner_confirm_frames or self._corner_reject_reason:
                self._last_forward_corner = self._forward_corner_snapshot()
            self._reset_forward_corner()
        elif self.field_degraded_grace and serial_state == SerialState.ARMED:
            stamp = path.command.timestamp
            if decision.state == "FOLLOW_LINE" or supported_tracking:
                if self._last_field_frame is not None:
                    last_id, last_stamp = self._last_field_frame
                    if path.command.frame_id != last_id + 1 or stamp - last_stamp >= self.degraded_frame_s:
                        self._tracking_frames = 0
                self._tracking_frames = min(self._tracking_frames + 1, FIELD_TRACKING_RECOVERY_FRAMES)
                if self._tracking_frames == FIELD_TRACKING_RECOVERY_FRAMES:
                    self._field_deadline = None
                    self._pivot_deadline = None
                elif self._field_deadline is not None:
                    valid_until = stamp + self.degraded_frame_s
                    if self.pwm_field_mapper is None:
                        valid_until = min(valid_until, self._field_deadline)
                    decision = replace(decision, motion_valid_until=valid_until)
                if self._pivot_deadline is not None:
                    self._pivot_reacquiring = True
            elif decision.motion_valid_until is not None:
                self._tracking_frames = 0
                if self._field_deadline is None:
                    self._field_deadline = stamp + self.degraded_episode_s
            self._last_field_frame = path.command.frame_id, stamp
            self._field_frame_deadline = decision.motion_valid_until
            if self.field_pivot_recovery and decision.state in ("FOLLOW_LINE", "DEGRADED"):
                self._last_heading = path.geometry.heading_error_rad
        return decision

    def _reset_field_tracking(self):
        self._tracking_frames = 0
        self._last_field_frame = None
        self._field_deadline = None
        self._field_frame_deadline = None

    def _reset_pivot(self):
        self._pivot_deadline = None
        self._pivot_direction = None
        self._pivot_used = False
        self._pivot_reacquiring = False
        self._pivot_failed = False
        self._last_heading = None

    def _reset_forward_corner(self):
        self._corner_direction = None
        self._corner_confirm_direction = None
        self._corner_confirm_frames = 0
        self._corner_confirm_last_frame = None
        self._corner_confirm_reduced_frames = 0
        self._corner_started = None
        self._corner_degraded_started = None
        self._corner_degraded_encoder = None
        self._corner_start_encoder = None
        self._corner_last_encoder = None
        self._corner_tracking_frames = 0
        self._corner_distance_m = 0.0
        self._corner_degraded_distance_m = 0.0
        self._corner_fallback_active = False
        self._corner_fallback_progress_rad = None
        self._corner_fallback_pwm = None
        self._corner_reject_reason = None

    @property
    def forward_corner_debug(self):
        return self._forward_corner_snapshot() if (
            self._corner_direction is not None or self._corner_confirm_frames or self._corner_reject_reason
        ) else (self._last_forward_corner or self._forward_corner_snapshot())

    def _forward_corner_snapshot(self):
        return {
            "enabled": self.field_forward_corner,
            "state": ("ENCODER_ARC_FALLBACK" if self._corner_fallback_active else
                      "CORNER_CONFIRMING" if self._corner_direction is None
                      and self._corner_confirm_reduced_frames > 0 else
                      "FORWARD_DEGRADED_CORNER" if self._corner_degraded_started is not None else
                      "FORWARD_CORNER" if self._corner_direction is not None else "APPROACH"),
            "direction": self._corner_direction,
            "confirmed_frames": self._corner_confirm_frames,
            "confirming_reduced_frames": self._corner_confirm_reduced_frames,
            "degraded_elapsed_s": (None if self._corner_degraded_started is None else
                                    max(0.0, self.last_timestamp - self._corner_degraded_started)),
            "degraded_distance_m": self._corner_degraded_distance_m,
            "corner_distance_m": self._corner_distance_m,
            "fallback_active": self._corner_fallback_active,
            "fallback_progress_deg": (None if self._corner_fallback_progress_rad is None else
                                       self._corner_fallback_progress_rad * 180 / 3.141592653589793),
            "fallback_target_deg": self.corner_target_turn_rad * 180 / 3.141592653589793,
            "fallback_pwm": self._corner_fallback_pwm,
            "reject_reason": self._corner_reject_reason,
        }

    @staticmethod
    def _curve_candidate(path):
        geometry_curvature = path.geometry.curvature_estimate
        if geometry_curvature is not None and isfinite(geometry_curvature) \
                and abs(geometry_curvature) >= FIELD_CORNER_MIN_CURVATURE:
            return 1 if geometry_curvature > 0 else -1
        heading = path.geometry.heading_error_rad
        pursuit_curvature = path.command.target_curvature
        if (heading is None or not isfinite(heading) or abs(heading) < FIELD_CORNER_FALLBACK_MIN_HEADING_RAD
                or pursuit_curvature is None or not isfinite(pursuit_curvature)
                or abs(pursuit_curvature) < FIELD_CORNER_FALLBACK_MIN_COMMAND_CURVATURE
                or heading * pursuit_curvature <= 0):
            return None
        return 1 if pursuit_curvature > 0 else -1

    @staticmethod
    def _valid_encoder(encoder_sample, now):
        if not isinstance(encoder_sample, tuple) or len(encoder_sample) != 2:
            return None
        stamp, encoder = encoder_sample
        if (not isfinite(stamp) or not 0 <= now - stamp <= FIELD_CORNER_MAX_ENCODER_AGE_S
                or not isinstance(encoder, dict) or not encoder.get("left_valid")
                or not encoder.get("right_valid")):
            return None
        counts = (encoder.get("left_count"), encoder.get("right_count"))
        if any(type(value) is not int or value < 0 for value in counts):
            return None
        return counts

    def _forward_corner(self, vision, path, now, encoder_sample, marker_suspected, pwm, wheels, reduced):
        motion = path.command
        self._corner_reject_reason = None
        heading = path.geometry.heading_error_rad
        curvature = path.geometry.curvature_estimate
        curve_direction = self._curve_candidate(path)
        encoder = self._valid_encoder(encoder_sample, now)
        if marker_suspected:
            self._corner_reject_reason = "MARKER_SUSPECTED"
            return "field_forward_corner_marker"
        if self._corner_direction is not None and encoder is not None and self._corner_last_encoder is not None:
            if any(current < previous for current, previous in zip(encoder, self._corner_last_encoder)):
                self._corner_reject_reason = "ENCODER_RESET_OR_REVERSE"
                return "field_forward_corner_encoder_direction"
            self._corner_last_encoder = encoder
        if vision.tracking_state in (TrackingState.TRACKING, TrackingState.DEGRADED):
            self._corner_fallback_active = False
            self._corner_fallback_pwm = None

        if vision.tracking_state == TrackingState.TRACKING:
            if curve_direction is not None:
                consecutive = (self._corner_confirm_last_frame is not None
                               and motion.frame_id == self._corner_confirm_last_frame + 1)
                if self._corner_confirm_direction == curve_direction and consecutive:
                    self._corner_confirm_frames += 1
                else:
                    self._corner_confirm_direction = curve_direction
                    self._corner_confirm_frames = 1
                self._corner_confirm_last_frame = motion.frame_id
                if self._corner_direction is None and self._corner_confirm_frames >= FIELD_CORNER_CONFIRM_FRAMES:
                    self._corner_direction = curve_direction
                    self._corner_started = motion.timestamp
                    self._corner_start_encoder = encoder
                    self._corner_last_encoder = encoder
            elif self._corner_direction is None:
                self._corner_confirm_direction = None
                self._corner_confirm_frames = 0
                self._corner_confirm_last_frame = None

            if self._corner_direction is not None:
                self._corner_tracking_frames += 1
                if self._corner_start_encoder is None and encoder is not None:
                    self._corner_start_encoder = encoder
                if encoder is not None and self._corner_start_encoder is not None:
                    if any(current < start for current, start in zip(encoder, self._corner_start_encoder)):
                        self._corner_reject_reason = "ENCODER_RESET_OR_REVERSE"
                        return "field_forward_corner_encoder_direction"
                    self._corner_distance_m = (sum(current - start for current, start in
                                                    zip(encoder, self._corner_start_encoder)) / 2
                                               * self.meters_per_encoder_pulse)
                if motion.timestamp - self._corner_started > FIELD_CORNER_MAX_TOTAL_S:
                    self._corner_reject_reason = "CORNER_TIME_BUDGET"
                    return "field_forward_corner_total_timeout"
                if self._corner_distance_m > FIELD_CORNER_MAX_TOTAL_DISTANCE_M:
                    self._corner_reject_reason = "CORNER_DISTANCE_BUDGET"
                    return "field_forward_corner_total_distance"
                if self._corner_tracking_frames >= FIELD_CORNER_EXIT_FRAMES and curve_direction is None:
                    self._reset_forward_corner()
            elif reduced:
                if (curve_direction is None or self._corner_confirm_direction != curve_direction
                        or self._corner_confirm_frames < 1):
                    self._corner_reject_reason = "CORNER_NOT_CONFIRMED"
                    return "field_forward_corner_unconfirmed"
                self._corner_confirm_reduced_frames += 1
                if self._corner_confirm_reduced_frames > FIELD_CORNER_CONFIRM_FRAMES:
                    self._corner_reject_reason = "CORNER_CONFIRMATION_TIMEOUT"
                    return "field_forward_corner_confirm_timeout"
                if self._corner_started is None:
                    self._corner_started = motion.timestamp
                    self._corner_start_encoder = encoder
            else:
                self._corner_confirm_reduced_frames = 0
                return None

            if not reduced:
                return None
            return self._forward_corner_supported(vision, path, motion, now, encoder_sample,
                                                  marker_suspected, pwm, wheels)

        if vision.tracking_state != TrackingState.DEGRADED:
            self._corner_reject_reason = "VISION_STATE"
            return "field_forward_corner_vision_state"
        if self._corner_direction is None:
            if curve_direction is None:
                self._corner_reject_reason = "CORNER_NOT_CONFIRMED"
                return "field_forward_corner_unconfirmed"
            consecutive = (self._corner_confirm_last_frame is not None
                           and motion.frame_id == self._corner_confirm_last_frame + 1)
            if self._corner_confirm_direction == curve_direction and consecutive:
                self._corner_confirm_frames += 1
            else:
                self._corner_confirm_direction = curve_direction
                self._corner_confirm_frames = 1
                self._corner_confirm_reduced_frames = 0
            self._corner_confirm_last_frame = motion.frame_id
            self._corner_confirm_reduced_frames += 1
            if self._corner_confirm_reduced_frames > FIELD_CORNER_CONFIRM_FRAMES:
                self._corner_reject_reason = "CORNER_CONFIRMATION_TIMEOUT"
                return "field_forward_corner_confirm_timeout"
            if self._corner_confirm_frames >= FIELD_CORNER_CONFIRM_FRAMES:
                self._corner_direction = curve_direction
                self._corner_started = motion.timestamp
                self._corner_start_encoder = encoder
                self._corner_last_encoder = encoder
            else:
                # A few DEGRADED frames may bridge corner entry only while each
                # frame independently retains a supported, forward target.
                if self._corner_started is None:
                    self._corner_started = motion.timestamp
                    self._corner_start_encoder = encoder
                return self._forward_corner_supported(vision, path, motion, now, encoder_sample,
                                                      marker_suspected, pwm, wheels)
        return self._forward_corner_supported(vision, path, motion, now, encoder_sample,
                                              marker_suspected, pwm, wheels)

    def _forward_corner_supported(self, vision, path, motion, now, encoder_sample,
                                  marker_suspected, pwm, wheels):
        heading = path.geometry.heading_error_rad
        expected_direction = self._corner_direction or self._corner_confirm_direction
        if (marker_suspected or expected_direction not in (-1, 1)):
            self._corner_reject_reason = "MARKER_OR_DIRECTION_UNAVAILABLE"
            return "field_forward_corner_marker_or_direction"
        if (heading is None or not isfinite(heading)
                or motion.target_curvature is None or not isfinite(motion.target_curvature)
                or heading * expected_direction <= 0
                or motion.target_curvature * expected_direction <= 0):
            self._corner_reject_reason = "CURVE_DIRECTION_MISMATCH"
            return "field_forward_corner_direction"
        if (path.lookahead is None or not motion.valid or path.lookahead.forward <= 0
                or path.lookahead_debug is None):
            self._corner_reject_reason = "NO_CURRENT_LOOKAHEAD"
            return "lookahead_unavailable"
        if (motion.confidence < FIELD_CORNER_MIN_CONFIDENCE
                or path.lookahead_debug.target_confidence is None
                or not FIELD_CORNER_MIN_CONFIDENCE <= path.lookahead_debug.target_confidence <= 1):
            self._corner_reject_reason = "LOW_CONFIDENCE"
            return "field_forward_corner_confidence"
        normal_rows = {point.row for point in path.geometry.centerline_points if not point.partial}
        support_rows = set(path.lookahead_debug.target_support_rows)
        if len(support_rows) < FIELD_CORNER_MIN_TARGET_SUPPORT or not support_rows <= normal_rows:
            self._corner_reject_reason = "INSUFFICIENT_CURRENT_SUPPORT"
            return "field_forward_corner_support"
        if min(wheels) <= 0 or min(pwm) <= 0:
            self._corner_reject_reason = "NON_FORWARD_WHEEL_COMMAND"
            return "field_forward_corner_zero_wheel"
        encoder = self._valid_encoder(encoder_sample, now)
        if encoder is None:
            self._corner_reject_reason = "ENCODER_STALE_OR_INVALID"
            return "field_forward_corner_encoder"

        if self._corner_started is None:
            self._corner_started = motion.timestamp
            self._corner_start_encoder = encoder
        if motion.timestamp - self._corner_started > FIELD_CORNER_MAX_TOTAL_S:
            self._corner_reject_reason = "CORNER_TIME_BUDGET"
            return "field_forward_corner_total_timeout"
        if self._corner_start_encoder is None:
            self._corner_start_encoder = encoder
        if any(current < start for current, start in zip(encoder, self._corner_start_encoder)):
            self._corner_reject_reason = "ENCODER_RESET_OR_REVERSE"
            return "field_forward_corner_encoder_direction"
        self._corner_distance_m = (sum(current - start for current, start in
                                        zip(encoder, self._corner_start_encoder)) / 2
                                   * self.meters_per_encoder_pulse)
        if self._corner_distance_m > FIELD_CORNER_MAX_TOTAL_DISTANCE_M:
            self._corner_reject_reason = "CORNER_DISTANCE_BUDGET"
            return "field_forward_corner_total_distance"

        self._corner_tracking_frames = 0
        if self._corner_degraded_started is None:
            self._corner_degraded_started = motion.timestamp
            self._corner_degraded_encoder = encoder
        elapsed = motion.timestamp - self._corner_degraded_started
        if elapsed > FIELD_CORNER_MAX_DEGRADED_S:
            self._corner_reject_reason = "DEGRADED_TIME_BUDGET"
            return "field_forward_corner_degraded_timeout"
        if any(current < start for current, start in zip(encoder, self._corner_degraded_encoder)):
            self._corner_reject_reason = "ENCODER_RESET_OR_REVERSE"
            return "field_forward_corner_encoder_direction"
        self._corner_degraded_distance_m = (sum(current - start for current, start in
                                                 zip(encoder, self._corner_degraded_encoder)) / 2
                                            * self.meters_per_encoder_pulse)
        if self._corner_degraded_distance_m > FIELD_CORNER_MAX_DEGRADED_DISTANCE_M:
            self._corner_reject_reason = "DEGRADED_DISTANCE_BUDGET"
            return "field_forward_corner_degraded_distance"
        return None

    def _forward_arc_fallback(self, vision, path, now, encoder_sample, marker_suspected):
        """Continue a confirmed semicircle from encoders when scanlines disappear."""
        motion = path.command
        if vision.reason != "insufficient_scanlines":
            self._corner_reject_reason = "LOST_REASON_NOT_RECOVERABLE"
            return AutonomousDecision("LOST_LINE", stop_reason=motion.stop_reason or "line_lost")
        if marker_suspected or self._corner_direction not in (-1, 1):
            self._corner_reject_reason = "MARKER_OR_UNCONFIRMED_CORNER"
            return AutonomousDecision("LOST_LINE", stop_reason=motion.stop_reason or "line_lost")
        encoder = self._valid_encoder(encoder_sample, now)
        if encoder is None or self._corner_start_encoder is None:
            self._corner_reject_reason = "ENCODER_STALE_OR_INVALID"
            return AutonomousDecision("STOPPED", stop_reason="field_forward_corner_encoder")
        start_left, start_right = self._corner_start_encoder
        left_count, right_count = encoder
        if left_count < start_left or right_count < start_right:
            self._corner_reject_reason = "ENCODER_RESET_OR_REVERSE"
            return AutonomousDecision("STOPPED", stop_reason="field_forward_corner_encoder_direction")
        if self._corner_last_encoder is not None and (
                left_count < self._corner_last_encoder[0] or right_count < self._corner_last_encoder[1]):
            self._corner_reject_reason = "ENCODER_RESET_OR_REVERSE"
            return AutonomousDecision("STOPPED", stop_reason="field_forward_corner_encoder_direction")
        self._corner_last_encoder = encoder

        left_m = (left_count - start_left) * self.meters_per_encoder_pulse
        right_m = (right_count - start_right) * self.meters_per_encoder_pulse
        travelled = (left_m + right_m) / 2
        progress = self._corner_direction * (right_m - left_m) / self.wheelbase_m
        self._corner_distance_m = travelled
        self._corner_fallback_progress_rad = max(0.0, progress)
        self._corner_fallback_active = True
        if travelled > FIELD_CORNER_MAX_TOTAL_DISTANCE_M:
            self._corner_reject_reason = "CORNER_DISTANCE_BUDGET"
            return AutonomousDecision("STOPPED", stop_reason="field_forward_corner_total_distance")
        if motion.timestamp - self._corner_started > FIELD_CORNER_MAX_TOTAL_S:
            self._corner_reject_reason = "CORNER_TIME_BUDGET"
            return AutonomousDecision("STOPPED", stop_reason="field_forward_corner_total_timeout")
        if progress < -0.15:
            self._corner_reject_reason = "ENCODER_TURN_DIRECTION_MISMATCH"
            return AutonomousDecision("STOPPED", stop_reason="field_forward_corner_encoder_direction")
        if progress >= self.corner_target_turn_rad:
            self._corner_reject_reason = "ENCODER_ARC_COMPLETE"
            return AutonomousDecision("STOPPED", stop_reason="field_forward_corner_arc_complete")

        inner = round(self.base_pwm * (self.corner_radius_m - self.wheelbase_m / 2)
                      / self.corner_radius_m)
        outer = round(self.base_pwm * (self.corner_radius_m + self.wheelbase_m / 2)
                      / self.corner_radius_m)
        pwm = (inner, outer) if self._corner_direction > 0 else (outer, inner)
        if max(pwm) > self.pwm_limit:
            scale = self.pwm_limit / max(pwm)
            pwm = tuple(round(value * scale) for value in pwm)
        self._corner_fallback_pwm = pwm
        self._corner_reject_reason = None
        return AutonomousDecision("FORWARD_ARC_FALLBACK", pwm,
                                  motion_valid_until=motion.timestamp + FIELD_CORNER_FRAME_LEASE_S)

    def _pivot(self, vision, path, now, serial_state, direction, *, degraded_start=False):
        motion = path.command
        if not self.field_pivot_recovery or serial_state != SerialState.ARMED:
            return None
        if self._pivot_failed:
            return AutonomousDecision("STOPPED", stop_reason="pivot_recovery_locked")
        if path.geometry.coordinate_space != CoordinateSpace.GROUND_SPACE:
            return None if self._pivot_deadline is None else AutonomousDecision("STOPPED", stop_reason="metric_calibration_required")
        if self._pivot_deadline is None:
            visible_loss = (vision.tracking_state == TrackingState.LOST
                            and vision.reason == "insufficient_scanlines")
            supported_degraded = (degraded_start and vision.tracking_state == TrackingState.DEGRADED
                                  and motion.valid and path.lookahead is not None and motion.confidence >= .50
                                  and path.lookahead_debug is not None
                                  and path.lookahead_debug.target_confidence is not None
                                  and path.lookahead_debug.target_confidence >= .50
                                  and path.geometry.heading_error_rad is not None and direction in (-1, 1)
                                  and path.geometry.heading_error_rad * direction >= FIELD_NEAR_CURVE_HEADING_RAD
                                  and set(path.lookahead_debug.target_support_rows) == {
                                      point.row for point in path.geometry.centerline_points if not point.partial} == {
                                      row.y for row in sorted(vision.scanline_results, key=lambda row: row.y, reverse=True)[:2]})
            if (self._pivot_used or not (visible_loss or supported_degraded) or direction not in (-1, 1)
                    or self._last_heading is None or not isfinite(self._last_heading)
                    or self._last_heading * direction < FIELD_NEAR_CURVE_HEADING_RAD
                    or self._last_field_frame is None):
                return None
            if any(deadline is not None and now >= deadline
                   for deadline in (self._field_deadline, self._field_frame_deadline)):
                return None
            self._pivot_deadline = motion.timestamp + FIELD_PIVOT_WINDOW_S
            self._pivot_direction = direction
            self._pivot_used = True
            self._field_deadline = self._pivot_deadline
        if now >= self._pivot_deadline:
            return AutonomousDecision("STOPPED", stop_reason="pivot_recovery_timeout")
        if (vision.tracking_state == TrackingState.TRACKING and motion.valid and path.lookahead is not None
                and motion.command_state == CommandState.FOLLOW):
            return None
        if (self._pivot_reacquiring or direction != self._pivot_direction
                or vision.tracking_state not in (TrackingState.LOST, TrackingState.DEGRADED, TrackingState.TRACKING)
                or (vision.tracking_state == TrackingState.LOST and vision.reason != "insufficient_scanlines")
                or self._last_field_frame is None):
            return AutonomousDecision("STOPPED", stop_reason="pivot_evidence_lost")
        frame_id, stamp = self._last_field_frame
        deadline = min(motion.timestamp + FIELD_PIVOT_LEASE_S, self._pivot_deadline)
        if motion.frame_id != frame_id + 1 or motion.timestamp - stamp >= FIELD_PIVOT_LEASE_S or now >= deadline:
            return AutonomousDecision("STOPPED", stop_reason="pivot_recovery_timeout")
        pwm = (-FIELD_PIVOT_REVERSE_PWM, 180)
        if direction < 0:
            pwm = pwm[::-1]
        return AutonomousDecision("PIVOT_RECOVERY", pwm, motion_valid_until=deadline)

    def _plan(self, vision, path, now, serial_state, recovery_direction, encoder_sample=None, telemetry_sample=None,
              marker_suspected=False):
        if serial_state == SerialState.FAULT:
            return AutonomousDecision("FAULT", stop_reason="serial_fault")
        if serial_state not in (SerialState.LOCKED, SerialState.ARMED):
            return AutonomousDecision("IDLE_LOCKED", stop_reason=serial_state.value.lower())
        if vision.tracking_state == TrackingState.CAMERA_FAULT:
            return AutonomousDecision("FAULT", stop_reason=vision.reason or "camera_fault")
        motion = path.command
        age = now - motion.timestamp
        if (motion.stop_reason == "stale_frame" or not isfinite(age) or not 0 <= age <= MAX_AGE_S
                or (self.last_frame is not None and
                    (motion.frame_id <= self.last_frame or motion.timestamp <= self.last_timestamp))):
            return AutonomousDecision("STOPPED", stop_reason="stale_frame")
        self.last_frame, self.last_timestamp = motion.frame_id, motion.timestamp
        pivot = self._pivot(vision, path, now, serial_state, recovery_direction)
        if pivot is not None:
            return pivot
        if vision.tracking_state == TrackingState.LOST:
            if self.field_forward_corner:
                return self._forward_arc_fallback(vision, path, now, encoder_sample, marker_suspected)
            return AutonomousDecision("LOST_LINE", stop_reason=motion.stop_reason or "line_lost")
        if path.geometry.coordinate_space != CoordinateSpace.GROUND_SPACE:
            return AutonomousDecision("STOPPED", stop_reason="metric_calibration_required")
        if not motion.valid or path.lookahead is None:
            return AutonomousDecision("STOPPED", stop_reason=motion.stop_reason or "lookahead_unavailable")
        if not self.min_confidence <= motion.confidence <= 1:
            return AutonomousDecision("STOPPED", stop_reason="low_confidence")
        left, right = motion.target_left_wheel_velocity, motion.target_right_wheel_velocity
        if not all(isfinite(value) and value >= 0 for value in (left, right)):
            return AutonomousDecision("STOPPED", stop_reason="invalid_wheel_setpoint")
        # Use the dimensionless ratio of the pursuit setpoints. This conversion
        # specifies duty only and does not estimate the motor's actual speed.
        base_pwm = self.pwm_field_mapper.nominal_pwm if self.pwm_field_mapper is not None else self.base_pwm
        scale = base_pwm / self.nominal_setpoint_mps
        peak = max(left, right)
        if peak * scale > self.pwm_limit:
            scale = self.pwm_limit / peak
        pwm = round(left * scale), round(right * scale)
        if pwm == STOP_PWM:
            return AutonomousDecision("STOPPED", stop_reason="zero_setpoint")
        reduced = (vision.tracking_state == TrackingState.DEGRADED
                   or motion.command_state == CommandState.REDUCED_SPEED)
        raw_pwm = pwm
        mapper = self.pwm_preview_mapper or self.pwm_field_mapper
        if mapper is not None:
            if self.pwm_preview_mapper is not None and serial_state != SerialState.LOCKED:
                return AutonomousDecision('STOPPED', stop_reason='pwm_preview_requires_locked_serial')
            if self.pwm_field_mapper is not None:
                encoder_reason = self.field_trial_encoder_gate.check(encoder_sample, now, serial_state == SerialState.ARMED)
                if encoder_reason:
                    return AutonomousDecision('STOPPED', stop_reason=encoder_reason, raw_pwm=raw_pwm)
                if marker_suspected:
                    return AutonomousDecision('STOPPED', stop_reason='field_trial_marker_suspected', raw_pwm=raw_pwm)
            debug = path.lookahead_debug
            normal_rows = {point.row for point in path.geometry.centerline_points if not point.partial}
            if (debug is None or len(normal_rows) < 3 or len(set(debug.target_support_rows)) != 2
                    or not set(debug.target_support_rows) <= normal_rows or debug.target_confidence is None
                    or min(debug.target_confidence, motion.confidence) < .60):
                return AutonomousDecision('STOPPED', stop_reason='pwm_mapping_insufficient_support', raw_pwm=raw_pwm)
            mapping = mapper.plan((left, right))
            mode = ('DUTY_RATIO_FIELD_TRIAL' if self.pwm_field_mapper is not None and mapper.curves is None else mapper.mode)
            if self.pwm_field_mapper is not None and mapping.reason == 'wheel_ratio_unreachable':
                mapping = mapper.plan_vision_trial((left, right))
                mode = 'SATURATED_VISION_FIELD_TRIAL'
            if mapping.reason:
                decision = AutonomousDecision('STOPPED', stop_reason=mapping.reason, raw_pwm=raw_pwm)
            elif self.pwm_field_mapper is not None and reduced:
                decision = self._field_degraded(vision, path, now, serial_state, (left, right), raw_pwm, mapping.duty)
            else:
                decision = AutonomousDecision('DEGRADED' if reduced else 'FOLLOW_LINE', mapping.duty, raw_pwm=raw_pwm)
            return replace(decision, pwm_mapping_mode=mode, pwm_mapping_scale=mapping.speed_scale)
        if self.field:
            corner_reject = None
            if self.field_forward_corner:
                corner_reject = self._forward_corner(vision, path, now, encoder_sample,
                                                     marker_suspected, pwm, (left, right), reduced)
                if corner_reject is not None:
                    return AutonomousDecision("STOPPED", stop_reason=corner_reject, raw_pwm=raw_pwm)
                if reduced:
                    state = ("FORWARD_CORNER_CONFIRMING" if vision.tracking_state == TrackingState.TRACKING
                             and self._corner_direction is None else "FORWARD_DEGRADED_CORNER")
                    return AutonomousDecision(state, pwm, raw_pwm=raw_pwm,
                                              motion_valid_until=min(
                                                  path.command.timestamp + FIELD_CORNER_FRAME_LEASE_S,
                                                  self._corner_degraded_started + FIELD_CORNER_MAX_DEGRADED_S))
            # The full PWM range provides steering headroom. Preserve the
            # pursuit setpoints, including reduced speed, unless saturation is needed.
            if reduced:
                if self.field_degraded_grace:
                    decision = self._field_degraded(vision, path, now, serial_state, (left, right), raw_pwm, pwm)
                    if decision.stop_reason == "field_degraded_support":
                        pivot = self._pivot(vision, path, now, serial_state, recovery_direction, degraded_start=True)
                        if pivot is not None:
                            return pivot
                    return decision
                return AutonomousDecision("STOPPED", stop_reason="field_tracking_required", raw_pwm=raw_pwm)
            return AutonomousDecision("FOLLOW_LINE", pwm, raw_pwm=raw_pwm)
        lowest = min(value for value in pwm if value)
        if lowest < MIN_ACTIVE_PWM:
            if reduced:
                return AutonomousDecision("STOPPED", stop_reason="degraded_pwm_below_floor", raw_pwm=raw_pwm)
            # Raise the active pair together, then compress its span if the
            # faster wheel would exceed the ceiling. Preserve a commanded zero.
            span = max(pwm) - lowest
            gain = (LIFTED_PWM_LIMIT - MIN_ACTIVE_PWM) / max(span, LIFTED_PWM_LIMIT - MIN_ACTIVE_PWM)
            pwm = (MIN_ACTIVE_PWM + round((pwm[0] - lowest) * gain) if pwm[0] else 0,
                   MIN_ACTIVE_PWM + round((pwm[1] - lowest) * gain) if pwm[1] else 0)
        state = "DEGRADED" if reduced else "FOLLOW_LINE"
        return AutonomousDecision(state, pwm, raw_pwm=raw_pwm)

    def _field_degraded(self, vision, path, now, serial_state, wheels, raw_pwm, pwm):
        motion = path.command
        debug = path.lookahead_debug
        episode_deadline = self._field_deadline
        if episode_deadline is None:
            episode_deadline = motion.timestamp + self.degraded_episode_s
        deadline = motion.timestamp + self.degraded_frame_s
        if self.pwm_field_mapper is None:
            deadline = min(deadline, episode_deadline)
        if serial_state != SerialState.ARMED:
            return AutonomousDecision("STOPPED", stop_reason="field_tracking_required", raw_pwm=raw_pwm)
        vision_tracking = self.pwm_field_mapper is not None and vision.tracking_state == TrackingState.TRACKING
        if not vision_tracking and self._field_deadline is None and self._tracking_frames < FIELD_TRACKING_RECOVERY_FRAMES:
            return AutonomousDecision("STOPPED", stop_reason="field_degraded_tracking_required", raw_pwm=raw_pwm)
        if self._last_field_frame is None:
            return AutonomousDecision("STOPPED", stop_reason="field_degraded_tracking_required", raw_pwm=raw_pwm)
        last_id, last_stamp = self._last_field_frame
        if (now >= deadline or (not vision_tracking and now >= episode_deadline) or motion.frame_id != last_id + 1
                or motion.timestamp - last_stamp >= self.degraded_frame_s):
            return AutonomousDecision("STOPPED", stop_reason="field_degraded_timeout", raw_pwm=raw_pwm)
        normals = [point for point in path.geometry.centerline_points if not point.partial]
        normal_rows = {point.row for point in normals}
        confidence_floor = max(self.min_confidence, FIELD_DEGRADED_CONFIDENCE)
        near_curve = False
        if len(normal_rows) == 3:
            # Three contiguous near-field observations can still support a
            # target when a steep curve leaves the upper image. Do not count
            # inferred partial centres, and keep the same episode deadline.
            nearest_rows = sorted(vision.scanline_results, key=lambda row: row.y, reverse=True)[:3]
            heading = path.geometry.heading_error_rad
            near_curve = (heading is not None and isfinite(heading)
                          and abs(heading) >= FIELD_NEAR_CURVE_HEADING_RAD
                          and len(nearest_rows) == 3 and {row.y for row in nearest_rows} == normal_rows
                          and all(point.quality >= FIELD_NEAR_CURVE_ROW_QUALITY for point in normals))
            if near_curve:
                confidence_floor = max(self.min_confidence, FIELD_NEAR_CURVE_CONFIDENCE)
        if (debug is None or len(set(debug.target_support_rows)) != 2
                or (len(normal_rows) < 4 and not near_curve) or not set(debug.target_support_rows) <= normal_rows
                or debug.target_confidence is None or not confidence_floor <= debug.target_confidence <= 1
                or not confidence_floor <= motion.confidence <= 1):
            return AutonomousDecision("STOPPED", stop_reason="field_degraded_support", raw_pwm=raw_pwm)
        if min(wheels) <= 0:
            return AutonomousDecision("STOPPED", stop_reason="field_degraded_zero_wheel", raw_pwm=raw_pwm)
        return AutonomousDecision("DEGRADED", pwm, raw_pwm=raw_pwm, motion_valid_until=deadline)


class MockPwmOutput:
    """Motor-free output model. An expired lease or STOP revokes the simulated ARM."""

    def __init__(self):
        self.applied_pwm = STOP_PWM
        self.armed = False
        self.sequence = 0
        self.deadline = None
        self.fault = None

    def arm(self, decision):
        if self.armed or self.fault or decision.target_pwm == STOP_PWM:
            return False
        self.armed = True
        return True

    def stop(self, fault=None):
        self.armed = False
        self.applied_pwm = STOP_PWM
        self.deadline = None
        if fault is not None:
            self.fault = fault

    def tick(self, now):
        if self.deadline is not None and now >= self.deadline:
            self.stop("lease_expired")

    def apply(self, decision, sequence, now):
        self.tick(now)
        if decision.target_pwm == STOP_PWM:
            self.stop()
            return False
        if not isfinite(now) or not all(0 <= pwm <= LIFTED_PWM_LIMIT for pwm in decision.target_pwm):
            self.stop("invalid_pwm")
            return False
        if not self.armed or sequence <= self.sequence:
            return False
        self.sequence = sequence
        self.deadline = now + LEASE_S
        self.applied_pwm = decision.target_pwm
        return True
