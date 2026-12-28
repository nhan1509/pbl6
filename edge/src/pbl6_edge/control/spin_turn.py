"""In-place half turn that ends on the line seen by the front camera.

A fast first part is followed by short bursts. After each burst the car rests and
looks for the line, so unknown floor friction cannot carry it past the line. The
single-channel encoders have no direction; their pulses only bound the turn.
"""
from collections import deque
from dataclasses import dataclass
from math import asin, atan2, degrees, radians, tan

TURN_REVERSE_PWM = 240
CAMERA_FORWARD_M = .165
SIDESTEP_M = .12


@dataclass(frozen=True)
class TurnStep:
    duty: tuple[int, int] = (0, 0)
    done: bool = False
    reason: str | None = None


def line_error(view):
    """Left-positive rotation (rad) that puts the camera on the line, or None.

    `view` is (source, position right of the image center in m, left-positive heading in rad).
    With a bar cluster in view only the direction counts, as the operator asked: the
    car must be square to the bars, wherever they are in the picture.
    """
    if view is None:
        return None
    source, right, heading = view
    if source == 'CLUSTER':
        return heading
    # Centering the camera comes first; the drive controller then removes a small angle.
    return .3*heading+.7*atan2(-right,CAMERA_FORWARD_M)


class HalfTurn:
    # START and END lie on opposite mat edges. On arrival at either one the mat is
    # on the left, so a left turn keeps the camera over the mat.
    def __init__(self, meters_per_pulse, *, direction=1, effective_wheelbase_m=.155, fast_until_deg=100.,
                 line_from_deg=110., search_deg=235., limit_deg=520., fast_mps=.11, start_pwm=205, min_pwm=190,
                 max_pwm=TURN_REVERSE_PWM, latency_s=.20, accept_deg=9., accept_offset_m=.040,
                 settle_s=.40, timeout_s=13., attempts=3,
                 advance_mps=.09, advance_tolerance_m=.015):
        if direction not in (-1,1) or not min_pwm <= start_pwm <= max_pwm <= TURN_REVERSE_PWM:
            raise ValueError('Invalid half-turn configuration')
        self.mpp, self.direction, self.wheelbase = meters_per_pulse, direction, effective_wheelbase_m
        self.fast_until, self.line_from, self.search, self.limit = (
            radians(v) for v in (fast_until_deg,line_from_deg,search_deg,limit_deg))
        self.fast_mps, self.start_pwm, self.min_pwm, self.max_pwm = fast_mps, start_pwm, min_pwm, max_pwm
        self.latency_s, self.settle_s = latency_s, settle_s
        self.accept, self.accept_offset = radians(accept_deg), accept_offset_m
        self.timeout_s, self.attempts = timeout_s, attempts
        self.advance_mps, self.advance_tolerance = advance_mps, advance_tolerance_m
        self.reset()

    @property
    def lateral(self):
        """Where the line passes the axle, meters to the right, from the accepted view."""
        return None if self.view is None else self.view[0]+CAMERA_FORWARD_M*tan(self.view[1])

    def recenter(self):
        """Plan a sidestep onto the line, or return False when the car already stands on it.

        The car points at the line, drives 12 cm and turns back. The line follower
        cannot pull in more than a few centimeters before the line leaves the picture.
        """
        lateral = self.lateral
        if lateral is None or abs(lateral) <= .02 or self.sidesteps >= 2:
            return False
        moved, steps = self.moved_m+self.advanced_m*(self.sidesteps > 0), self.sidesteps+1
        angle = asin(max(-.57,min(.57,lateral/SIDESTEP_M)))
        heading = self.view[1]
        self.reset(SIDESTEP_M,heading-angle)
        self.moved_m, self.sidesteps = moved, steps
        self.side = 1 if angle > 0 else -1
        self.after_advance = 'LOOK'
        self.found = True
        return True

    @property
    def progress_m(self):
        """Distance driven along the line since the half turn."""
        return self.moved_m+(self.advanced_m if self.sidesteps else 0.)

    def reset(self, advance_m=0., align_rad=0., *, bars_only=False):
        """Start a new turn, after driving straight ahead for `advance_m`.

        `bars_only` is for END: there a strip across the bars can look like a line,
        so only the bar cluster may confirm the direction.

        `align_rad` is the left-positive rotation that makes the car parallel to the
        line first; otherwise a skewed car would drive away from it.

        The camera sits ahead of the axle. A turn on a marker would leave the
        marker behind the picture, so the car first moves past it.
        """
        if not 0 <= advance_m <= .25:
            raise ValueError('Invalid advance before the turn')
        self.advance_m, self.advanced_m = advance_m, 0.
        self.align = max(-radians(35),min(radians(35),align_rad))
        self.aligned = 0.
        self.bars_only = bars_only
        self.moved_m, self.sidesteps, self.after_advance = 0., 0, 'FAST'
        self.bars = self.source = None
        self.view = self.near_at = None     # Pose accepted by verify; time of the last sight.
        self.attempt = 0
        self.total = 0.                 # Pulses-based angle of earlier phases.
        self.side = self.direction      # Current rotation: 1 left, -1 right.
        self.last_error = None
        self.found = self.swept = False
        self.kick = float(self.start_pwm)
        self.at_rest = deque(maxlen=5)
        self.begin()

    def begin(self):
        """Prepare the next armed phase after a confirmed stop."""
        self.started = self.base = self.counts = self.sampled_at = None
        self.mode = 'LOOK' if self.attempt else 'FAST' if self.advance_m <= self.advance_tolerance else 'ALIGN' if abs(self.align) >= radians(5) else 'ADVANCE'
        self.moving = True
        self.nudge_s = .16
        self.mode_at = None
        self.history = deque(maxlen=4)
        self.pwm = [self.kick]*2
        self.pulse_at = None
        self.powered_s = 0.
        self.last_now = None
        self.errors = deque(maxlen=6)
        self.at_rest.clear()

    @property
    def turned(self):
        if self.base is None or self.mode in ('ALIGN','ADVANCE'):
            return self.total
        return self.total+sum(a-b for a,b in zip(self.counts,self.base))*self.mpp/self.wheelbase

    def near(self, now):
        """Heading of the last picture, while it still limits where to search."""
        return None if self.near_at is None or now-self.near_at[0] > .35 else self.near_at[1]

    @property
    def needs_view(self):
        """Skip the line search while its result would be ignored; short leases need a fast loop."""
        return self.found or (self.mode not in ('ALIGN','ADVANCE') and self.turned >= self.line_from-radians(25))

    @property
    def status(self):
        return dict(phase=self.mode,sidesteps=self.sidesteps,lateral_mm=None if self.lateral is None else round(self.lateral*1000),align_deg=round(degrees(self.align),1),aligned_deg=round(degrees(self.aligned),1),
                    source=self.source,attempt=self.attempt,side='LEFT' if self.side > 0 else 'RIGHT',
                    advance_m=round(self.advance_m,3),advanced_m=round(self.advanced_m,3),bars=self.bars,
                    turned_deg=round(degrees(self.turned),1),line_found=self.found,
                    line_error_deg=None if self.last_error is None else round(degrees(self.last_error),1),
                    pwm=[round(v) for v in self.pwm])

    def _set(self, mode, now):
        self.mode, self.mode_at = mode, now
        self.errors.clear()
        if mode == 'BURST':
            self.pwm = [self.kick]*2
            self.burst_counts, self.burst_moved_at = self.counts, None

    def _encoder(self, now, stamp, counts):
        if self.base is None:
            self.base = self.counts = counts
            self.pulse_at = [0.,0.]
        elif stamp > self.sampled_at:
            for i in range(2):
                if counts[i] > self.counts[i]:
                    self.pulse_at[i] = self.powered_s
            self.counts = counts
        else:
            return False
        self.sampled_at = stamp
        self.history.append((stamp,counts))
        return True

    def _fast(self, now, fresh):
        """Hold a wheel speed and equal wheel travel from 5 Hz encoder samples."""
        target = self.advance_mps if self.mode == 'ADVANCE' else self.fast_mps
        if fresh and now-self.mode_at >= .45:
            first = self.history[0]
            dt = self.sampled_at-first[0]
            if dt >= .3:
                lead = (self.counts[0]-self.base[0])-(self.counts[1]-self.base[1])
                for i, sign in enumerate((1,-1)):
                    speed = (self.counts[i]-first[1][i])*self.mpp/dt
                    change = 90.*(target-speed)-sign*max(-3,min(3,lead))
                    self.pwm[i] += max(-6.,min(6.,change))
        self._ramp(now,.40)

    def _ramp(self, now, quiet_s):
        for i in range(2):
            if self.powered_s-self.pulse_at[i] > quiet_s and now-self.ramp_at[i] >= .10:
                self.ramp_at[i] = now
                self.pwm[i] += 5.
            self.pwm[i] = max(float(self.min_pwm),min(float(self.max_pwm),self.pwm[i]))

    def _visible(self, now, view):
        if self.bars_only and view is not None and view[0] != 'CLUSTER':
            view = None
        error = line_error(view)
        if error is None:
            return None
        self.near_at = (now,view[2])
        if not self.found:
            # Before the line, a bar can look like a line that was already passed.
            if self.turned < self.line_from or (self.turned < radians(165) and self.side*error < radians(-6)):
                return None
        self.found = True
        self.last_error = error
        self.source = view[0] or 'LINE'
        self.errors.append((now,error))
        return error

    def _rate(self):
        """Turning rate toward the line from the camera, rad/s."""
        if len(self.errors) < 3:
            return None
        (t0,e0), (t1,e1) = self.errors[0], self.errors[-1]
        return None if t1-t0 < .06 else self.side*(e0-e1)/(t1-t0)

    def plan(self, now, encoder_sample, view):
        if encoder_sample is None or now-encoder_sample[0] > .5:
            return TurnStep(reason='turn_encoder_missing')
        stamp, data = encoder_sample
        fresh = self._encoder(now,stamp,(data['left_count'],data['right_count']))
        if self.started is None:
            self.started = self.last_now = now
            self.ramp_at = [now,now]
            self.mode_at = now
        if self.mode != 'LOOK' and (self.mode not in ('ALIGN','ADVANCE') or self.moving):
            self.powered_s += min(.1,now-self.last_now)
        self.last_now = now
        if now-self.started > self.timeout_s:
            return TurnStep(reason='turn_timeout' if self.found else 'turn_line_not_found')
        if self.turned > self.limit:
            return TurnStep(reason='turn_line_not_found')
        if max(self.powered_s-at for at in self.pulse_at) > 2.:
            return TurnStep(reason='turn_wheel_stalled')
        if self.mode == 'ALIGN':
            return self._align(now)
        if self.mode == 'ADVANCE':
            return self._advance(now,fresh)
        error = self._visible(now,view)
        if self.mode == 'FAST':
            if self.turned < self.fast_until and error is None:
                self._fast(now,fresh)
                return self._drive()
            self._set('LOOK',now)
        if self.mode == 'LOOK':
            return self._look(now,error)
        return self._burst(now,error)

    def _align(self, now):
        """Remove the skew of the stop with small nudges, counted from rest to rest."""
        side = 1 if self.align > 0 else -1
        if self.moving:
            if now-self.mode_at < self.nudge_s:
                left, right = (round(v) for v in self.pwm)
                return TurnStep(duty=(-left,right) if side > 0 else (left,-right))
            self.moving, self.mode_at = False, now
        # Encoder news comes at 5 Hz, and the car still rolls after power off.
        if now-self.mode_at < .60:
            return TurnStep()
        before, self.aligned = self.aligned, sum(a-b for a,b in zip(self.counts,self.base))*self.mpp/self.wheelbase
        step, missing = self.aligned-before, abs(self.align)-self.aligned
        if missing > radians(4):
            if step < radians(3):
                # The nudge did not turn the car: more torque, then more time.
                self.nudge_s = min(.40,self.nudge_s+(.04 if self.pwm[0] > self.kick else 0.))
                self.pwm = [min(float(self.max_pwm),v+6.) for v in self.pwm]
            elif step > missing:
                self.nudge_s = max(.10,self.nudge_s*.7)
            self.moving, self.mode_at = True, now
            return TurnStep()
        # Count the straight distance from here.
        self.base, self.pulse_at, self.powered_s = self.counts, [0.,0.], 0.
        self.pwm = [self.kick]*2
        self.history.clear()
        self.history.append((self.sampled_at,self.counts))
        self.ramp_at, self.mode, self.mode_at, self.moving = [now,now], 'ADVANCE', now, True
        return TurnStep()

    def _advance(self, now, fresh):
        """Drive straight by encoder; rest, then correct a short stop."""
        self.advanced_m = sum(a-b for a,b in zip(self.counts,self.base))*self.mpp/2
        missing = self.advance_m-self.advanced_m
        if self.moving:
            first, speed = self.history[0], 0.
            if self.sampled_at-first[0] >= .15:
                speed = sum(a-b for a,b in zip(self.counts,first[1]))*self.mpp/2/(self.sampled_at-first[0])
            # The newest pulses are old and the car still rolls after power off.
            if missing > speed*(now-self.sampled_at+.12):
                self._fast(now,fresh)
                left, right = (round(v) for v in self.pwm)
                return TurnStep(duty=(left,right))
            self.moving, self.mode_at = False, now
        if now-self.mode_at < .60:
            return TurnStep()
        if missing > self.advance_tolerance:
            self.moving, self.mode_at, self.ramp_at = True, now, [now,now]
            self.history.clear()
            self.history.append((self.sampled_at,self.counts))
            self.pwm = [self.kick]*2
            return TurnStep()
        # Count the rotation from here.
        self.base, self.pulse_at, self.powered_s = self.counts, [0.,0.], 0.
        self.pwm = [self.kick]*2
        self.history.clear()
        self.history.append((self.sampled_at,self.counts))
        self.started, self.ramp_at = now, [now,now]
        self._set(self.after_advance,now)
        return TurnStep()

    def _look(self, now, error):
        if now-self.mode_at < self.settle_s:
            return TurnStep()
        rate = self._rate()
        if error is not None:
            if rate is not None and abs(rate) > radians(12) and now-self.mode_at < 1.:
                return TurnStep()
            if abs(error) <= self.accept:
                return TurnStep(done=True)
            side = 1 if error > 0 else -1
            if side != self.side:
                self.kick = max(float(self.min_pwm),self.kick-5.)
            self.side = side
        elif not self.found and not self.swept and self.turned > self.search:
            # A whole half turn without a line: look once on the way back.
            self.swept, self.side = True, -self.side
        elif self.found and self.last_error is not None and self.side*self.last_error < radians(15):
            # The line was seen near the middle and is gone: it was passed.
            self.side, self.last_error = -self.side, None
            self.kick = max(float(self.min_pwm),self.kick-5.)
        if max(self.powered_s-at for at in self.pulse_at) > .7:
            # One wheel drags the car around the other: give both more torque.
            self.kick = min(float(self.max_pwm),self.kick+10.)
        self._set('BURST',now)
        self.ramp_at = [now,now]
        return self._drive()

    def _burst(self, now, error):
        moved = sum(a-b for a,b in zip(self.counts,self.burst_counts))
        rate = self._rate()
        moving = moved >= 2 or (rate is not None and abs(rate) > radians(20))
        if moving and self.burst_moved_at is None:
            self.burst_moved_at = now
            # Encoder news is up to 0.2 s old; the wheels started at a lower duty.
            self.kick = max(float(self.min_pwm),min(float(self.max_pwm),max(self.pwm)-(4. if rate is not None else 8.)))
        if error is not None:
            remaining = self.side*error
            if remaining <= (max(0.,rate) if rate is not None else 0.)*self.latency_s:
                self._set('LOOK',now)
                return TurnStep()
            if self.burst_moved_at is not None and now-self.burst_moved_at > .45:
                self._set('LOOK',now)
                return TurnStep()
        elif self.burst_moved_at is not None and (moved >= 4 or now-self.burst_moved_at > .20):
            self._set('LOOK',now)
            return TurnStep()
        if self.burst_moved_at is None and now-self.mode_at > .25 and now-self.ramp_at[0] >= .08:
            self.ramp_at = [now,now]
            self.pwm = [min(float(self.max_pwm),v+4.) for v in self.pwm]
        return self._drive()

    def _drive(self):
        left, right = (round(v) for v in self.pwm)
        return TurnStep(duty=(-left,right) if self.side > 0 else (left,-right))

    def verify(self, view):
        """Judge the pose after the confirmed stop: WAIT, OK, RETRY or FAILED."""
        self.at_rest.append(view if view is None or view[0] == 'CLUSTER' or not self.bars_only else None)
        if len(self.at_rest) < self.at_rest.maxlen:
            return 'WAIT'
        seen = [v for v in self.at_rest if v is not None]
        self.at_rest.clear()
        if len(seen) >= 3:
            error = sorted(line_error(v) for v in seen)[len(seen)//2]
            offset = sorted(v[1] for v in seen)[len(seen)//2]
            self.last_error = error
            self.view = (offset,sorted(v[2] for v in seen)[len(seen)//2])
            by_bars = sum(v[0] == 'CLUSTER' for v in seen) >= 3
            if abs(error) <= self.accept+radians(2) and (by_bars or abs(offset) <= self.accept_offset):
                return 'OK'
        self.attempt += 1
        if self.attempt >= self.attempts:
            return 'FAILED'
        self.total = self.turned
        self.begin()
        return 'RETRY'
