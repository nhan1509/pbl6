"""Forward-only PWM planning; measured wheel curves or a dry-run duty model."""
from dataclasses import dataclass
from math import isfinite

USB_FIELD_CRUISE_PWM = 210
USB_FIELD_TURN_MIN_PWM = 150


@dataclass(frozen=True)
class PwmMappingResult:
    duty: tuple[int, int]
    reason: str | None = None
    speed_scale: float | None = None


class ForwardPwmMapper:
    def __init__(self, *, min_pwm=180, max_pwm=255, nominal_mps=.12, nominal_pwm=190, curves=None):
        if not (type(min_pwm) is int and type(max_pwm) is int and 0 < min_pwm <= nominal_pwm <= max_pwm <= 255
                and isfinite(nominal_mps) and nominal_mps > 0):
            raise ValueError('Invalid PWM mapping limits')
        self.min_pwm, self.max_pwm = min_pwm, max_pwm
        self.nominal_mps, self.nominal_pwm = nominal_mps, nominal_pwm
        self.curves = curves
        if curves is not None:
            if len(curves) != 2:
                raise ValueError('Two measured wheel curves required')
            for points in curves:
                if (len(points) < 3 or any(not isfinite(speed) or speed <= 0 or type(pwm) is not int
                                           or not min_pwm <= pwm <= max_pwm for pwm, speed in points)
                        or any(a[0] >= b[0] or a[1] >= b[1] for a, b in zip(points, points[1:]))):
                    raise ValueError('Wheel curves must be strictly increasing measured PWM/speed pairs')

    @property
    def mode(self):
        return 'MEASURED_LUT' if self.curves is not None else 'DUTY_RATIO_PREVIEW'

    @staticmethod
    def interpolate(points, speed):
        for (p0, v0), (p1, v1) in zip(points, points[1:]):
            if v0 <= speed <= v1:
                return round(p0 + (p1-p0)*(speed-v0)/(v1-v0))
        raise ValueError('Speed outside measured wheel curve')

    def plan(self, wheels):
        if len(wheels) != 2 or not all(isfinite(v) and v > 0 for v in wheels):
            return PwmMappingResult((0, 0), 'forward_positive_wheels_required')
        if self.curves is not None:
            limits = [(points[0][1], points[-1][1]) for points in self.curves]
        else:
            factor = self.nominal_mps / self.nominal_pwm
            limits = [(self.min_pwm*factor, self.max_pwm*factor)] * 2
        low = max(bounds[0]/v for v, bounds in zip(wheels, limits))
        high = min(bounds[1]/v for v, bounds in zip(wheels, limits))
        if low > high:
            return PwmMappingResult((0, 0), 'wheel_ratio_unreachable')
        scale = min(high, max(low, 1.0))
        if self.curves is None:
            duty = tuple(round(v*scale*self.nominal_pwm/self.nominal_mps) for v in wheels)
        else:
            # Bounds clamp only floating point roundoff at the measured endpoints.
            duty = tuple(self.interpolate(points, min(points[-1][1], max(points[0][1], v*scale)))
                         for v, points in zip(wheels, self.curves))
        if any(not self.min_pwm <= value <= self.max_pwm for value in duty):
            return PwmMappingResult((0, 0), 'wheel_mapping_out_of_range')
        return PwmMappingResult(duty, speed_scale=scale)

    def plan_vision_trial(self, wheels):
        """Keep the current visual steering demand within forward duty limits."""
        result = self.plan(wheels)
        if result.reason != 'wheel_ratio_unreachable' or self.curves is not None:
            return result
        scale = self.max_pwm / max(wheels)
        turn_min = min(self.min_pwm, USB_FIELD_TURN_MIN_PWM)
        duty = tuple(max(turn_min, round(value * scale)) for value in wheels)
        return PwmMappingResult(duty, speed_scale=scale * self.nominal_mps / self.nominal_pwm)

    def plan_observed_ratio(self, wheels, applied_pwm, measured_mps):
        """Local forward-duty correction using a recent actual motor response.

        Used only when the nominal duty ratio is infeasible. It is a bounded
        correction around the observed operating point, not a calibrated LUT.
        """
        if (self.curves is not None or len(wheels) != 2 or len(applied_pwm) != 2 or len(measured_mps) != 2
                or not all(isinstance(v, (int, float)) and isfinite(v) and v > 0 for v in wheels)
                or not all(type(p) is int and self.min_pwm <= p <= self.max_pwm for p in applied_pwm)
                or not all(isinstance(v, (int, float)) and isfinite(v) and v >= .03 for v in measured_mps)):
            return PwmMappingResult((0, 0), 'wheel_ratio_feedback_unavailable')
        # Require the measured operating point to be turning in the requested
        # direction. Do not infer an opposite-turn correction from a transient.
        if ((wheels[1]-wheels[0])*(measured_mps[1]-measured_mps[0]) <= 0
                or (wheels[1]-wheels[0])*(applied_pwm[1]-applied_pwm[0]) <= 0):
            return PwmMappingResult((0, 0), 'wheel_ratio_feedback_direction_mismatch')
        gains = tuple(v/p for v,p in zip(measured_mps,applied_pwm))
        if not .67 <= gains[1]/gains[0] <= 1.50:
            return PwmMappingResult((0,0), 'wheel_ratio_feedback_implausible')
        demand = tuple(v/gain for v,gain in zip(wheels,gains))
        low, high = self.min_pwm/min(demand), self.max_pwm/max(demand)
        if low > high:
            return PwmMappingResult((0,0), 'wheel_ratio_unreachable')
        scale = min(high, max(low, 1.0))
        desired = tuple(round(v*scale) for v in demand)
        # Limit change relative to actual applied duty, so repeated camera frames
        # cannot accumulate an unobserved correction ahead of encoder telemetry.
        duty = tuple(max(self.min_pwm, min(self.max_pwm, p+max(-12,min(12,d-p))))
                     for p,d in zip(applied_pwm,desired))
        if (wheels[1]-wheels[0])*(duty[1]-duty[0]) <= 0:
            return PwmMappingResult((0,0), 'wheel_ratio_feedback_direction_mismatch')
        return PwmMappingResult(duty, speed_scale=scale)

    def plan_near_limit_ratio(self, wheels, applied_pwm, measured_mps):
        """Bound a small infeasible ratio using the latest measured wheel response."""
        if (self.curves is not None or len(wheels) != 2 or len(applied_pwm) != 2 or len(measured_mps) != 2
                or not all(isinstance(v, (int, float)) and isfinite(v) and v > 0 for v in wheels)
                or not all(type(p) is int and self.min_pwm <= p <= self.max_pwm for p in applied_pwm)
                or not all(isinstance(v, (int, float)) and isfinite(v) and v >= .03 for v in measured_mps)):
            return PwmMappingResult((0, 0), 'wheel_ratio_feedback_unavailable')
        ratio = max(wheels) / min(wheels)
        if ratio > 1.03 * self.max_pwm / self.min_pwm:
            return PwmMappingResult((0, 0), 'wheel_ratio_unreachable')
        outside = 0 if wheels[0] > wheels[1] else 1
        inside = 1 - outside
        if applied_pwm[outside] <= applied_pwm[inside]:
            return PwmMappingResult((0, 0), 'wheel_ratio_feedback_direction_mismatch')
        measured_ratio = measured_mps[outside] / measured_mps[inside]
        if measured_ratio < .90:
            return PwmMappingResult((0, 0), 'wheel_ratio_feedback_direction_mismatch')
        if measured_ratio <= 1.0:
            # During acceleration the measured wheel speeds can briefly be almost
            # equal despite the correct duty differential. Approach the feasible
            # duty boundary gradually instead of estimating gains from that sample.
            duty = list(applied_pwm)
            duty[outside] = min(self.max_pwm, duty[outside]+12)
            duty[inside] = max(self.min_pwm, duty[inside]-12)
            return PwmMappingResult(tuple(duty))
        current = applied_pwm[outside]
        requested = round(current * ratio / measured_ratio)
        duty = list(applied_pwm)
        correction = max(-12, min(12, requested-current))
        duty[outside] = max(applied_pwm[inside]+1, min(self.max_pwm, current+correction))
        return PwmMappingResult(tuple(duty))
