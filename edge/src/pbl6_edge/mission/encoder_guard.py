"""Remove wheel pulses that the vehicle cannot physically have produced.

Field logs of 2026-12-27 show one wheel counter advancing by up to 100 pulses/s
while the motors were off and the other counter stood still. A slot encoder
resting on an edge, or a noisy supply, chatters this way.
"""
from math import ceil, inf

METERS_PER_PULSE = .01021
MAX_WHEEL_MPS = .45        # The fastest logged powered wheel speed is .26 m/s.
COAST_S = .6               # Wheels stop well within this time after PWM zero.
COAST_PULSES = 6           # Logged stops roll 2 to 5 pulses.
PUSHED_PULSES = 2          # Both wheels turning together means the car really moves.


class EncoderGuard:
    def __init__(self, meters_per_pulse=METERS_PER_PULSE):
        self.mpp = meters_per_pulse
        self.raw = self.corrected = self.stamp = None
        self.powered_at = None
        self.telemetry_seen = False
        self.coast = [COAST_PULSES]*2
        self.removed = [0, 0]

    def power(self, now, left_pwm, right_pwm):
        """Record telemetry; unknown duty counts as powered."""
        self.telemetry_seen = True
        if left_pwm != 0 or right_pwm != 0:
            self.powered_at = now
            self.coast = [COAST_PULSES]*2

    def update(self, now, counts):
        """Return corrected counts and the pulses removed from this sample."""
        if any(type(v) is not int or v < 0 for v in counts):
            return counts, (0, 0)
        if self.raw is None or any(a < b for a, b in zip(counts, self.raw)):
            # First sample, or the controller restarted. Expose a restart as is.
            self.raw = self.corrected = tuple(counts)
            self.stamp = now
            return self.corrected, (0, 0)
        delta = tuple(a-b for a, b in zip(counts, self.raw))
        dt = max(0., now-self.stamp)
        limit = ceil(MAX_WHEEL_MPS*dt/self.mpp)+2
        accepted = tuple(min(d, limit) for d in delta)
        since_power = inf if self.powered_at is None else now-dt-self.powered_at
        if self.telemetry_seen and since_power >= 0 and min(delta) < PUSHED_PULSES:
            # Motors off for the whole interval: only a short roll-out is real.
            accepted = tuple(min(a, c) if since_power < COAST_S else 0 for a, c in zip(accepted, self.coast))
            self.coast = [c-a for c, a in zip(self.coast, accepted)]
        self.raw, self.stamp = tuple(counts), now
        self.corrected = tuple(a+b for a, b in zip(self.corrected, accepted))
        removed = tuple(a-b for a, b in zip(delta, accepted))
        self.removed = [a+b for a, b in zip(self.removed, removed)]
        return self.corrected, removed
