"""Bounded first-pulse grace for the forward USB field trial."""
from math import isfinite


class FieldTrialEncoderGate:
    max_age_s = .35
    first_pulse_deadline_s = .50
    startup_deadline_s = .80

    def __init__(self):
        self.started = None
        self.baseline = None
        self.last_counts = None
        self.last_progress = None
        self.complete = False
        self.state = 'LOCKED'

    def check(self, sample, now, armed):
        if not armed:
            self.started = self.last_progress = None
            self.complete = False
            self.baseline = self.last_counts = None
            self.state = 'LOCKED'
        if sample is None or not isfinite(now - sample[0]) or not 0 <= now - sample[0] <= self.max_age_s:
            return 'field_trial_encoder_stale'
        stamp, data = sample
        counts = tuple(data.get(key) for key in ('left_count', 'right_count'))
        valid = tuple(data.get(key) is True for key in ('left_valid', 'right_valid'))
        if any(type(count) is not int or count < 0 for count in counts):
            return 'field_trial_encoder_counter_invalid'
        if not armed:
            if not all(valid):
                return 'field_trial_encoder_invalid'
            self.baseline = self.last_counts = counts
            return None
        if self.started is None:
            if not all(valid):
                return 'field_trial_encoder_invalid'
            self.started = now
            # First ARMED observation precedes this session's first PWM command.
            # Ignore pulses accumulated while the operator positioned the vehicle.
            self.baseline = counts
            self.last_counts = self.baseline
            self.last_progress = [now, now]
        if any(count < prior for count, prior in zip(counts, self.last_counts)):
            return 'field_trial_encoder_counter_regressed'
        for wheel, (count, prior) in enumerate(zip(counts, self.last_counts)):
            if count > prior:
                self.last_progress[wheel] = stamp
        self.last_counts = counts
        if self.complete:
            self.state = 'VALID'
            return None if all(valid) else 'field_trial_encoder_invalid'
        elapsed = now - self.started
        progress = tuple(count > base for count, base in zip(counts, self.baseline))
        if elapsed >= self.first_pulse_deadline_s and (
                not all(progress) or any(now - last > self.first_pulse_deadline_s for last in self.last_progress)):
            self.state = 'STARTUP_NO_PROGRESS'
            return 'field_trial_encoder_no_startup_progress'
        if all(progress) and all(valid):
            self.complete = True
            self.state = 'VALID'
            return None
        if elapsed >= self.startup_deadline_s:
            self.state = 'STARTUP_SPEED_UNREADY'
            return 'field_trial_encoder_speed_unready'
        self.state = 'STARTUP_WAITING_FOR_SPEED'
        return None

    def debug(self):
        return {'state': self.state, 'baseline_counts': self.baseline,
                'last_counts': self.last_counts, 'startup_complete': self.complete,
                'first_pulse_deadline_s': self.first_pulse_deadline_s,
                'startup_deadline_s': self.startup_deadline_s}
