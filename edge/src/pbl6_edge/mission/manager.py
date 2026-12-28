"""Nonblocking mission orchestration; the transport remains the motor authority."""
from dataclasses import dataclass
from enum import Enum
from math import isfinite
from uuid import uuid4


class State(str, Enum):
    IDLE = 'IDLE'
    PRECHECK = 'PRECHECK'
    PREPARING_PTZ = 'PREPARING_PTZ'
    RESET_STOPPING = 'RESET_STOPPING'
    RESETTING_PTZ = 'RESETTING_PTZ'
    ARMING = 'ARMING'
    NAVIGATING = 'NAVIGATING'
    STATION_STOPPING = 'STATION_STOPPING'
    STATION_TASK = 'STATION_TASK'
    STATION_EXIT = 'STATION_EXIT'
    INSPECTING = 'INSPECTING'
    END_STOPPING = 'END_STOPPING'
    END_TASK = 'END_TASK'
    TURNING = 'TURNING'
    TURN_STOPPING = 'TURN_STOPPING'
    COMPLETED = 'COMPLETED'
    PAUSED = 'PAUSED'
    FAULT_STOP = 'FAULT_STOP'
    ABORTED = 'ABORTED'


TERMINAL = (State.COMPLETED, State.FAULT_STOP, State.ABORTED)
MOVING = (State.NAVIGATING, State.STATION_EXIT)


def entered_motion_state(previous, current):
    """True when the state machine has just armed a new moving phase."""
    return current in MOVING and previous not in MOVING


def fresh_motion_frame(timestamp, now, max_age_s):
    """Leave a small deadline margin before handing a frame to the motor port."""
    return (all(isfinite(value) for value in (timestamp, now, max_age_s))
            and max_age_s > 0 and 0 <= now - timestamp <= max_age_s)


class MockStationTaskExecutor:
    def __init__(self, duration_s=3.):
        if not isfinite(duration_s) or duration_s <= 0:
            raise ValueError('Invalid task duration')
        self.duration_s = duration_s
        self.deadline = None

    def start_task(self, station_id, now):
        self.deadline = now + self.duration_s

    def poll_status(self, now):
        if self.deadline is None:
            return 'IDLE'
        return 'COMPLETED' if now >= self.deadline else 'RUNNING'

    def cancel_task(self):
        self.deadline = None

    def start_inspection(self, station_id, now):
        self.deadline = float('inf')

    def end_inspection(self):
        self.deadline = 0.
        return True


# From the axle after the half turn: END bars lie within .26 m, S06 ends at .50 m.
END_BARS_M = .33
# Last bar of S06..S01 on the way back, from the axle after the half turn, by the
# encoders. Pairs are .42 m apart; the left and right curve measured 1.45 and 1.37 m
# between stations in the field runs of 2026-12-28.
RETURN_STATIONS_M = (.52, .94, 2.39, 2.81, 4.18, 4.60)
STATIONS = len(RETURN_STATIONS_M)
# Bars ahead of the last station: START after S01, or the first bar of S01 after S02.
START_AHEAD_M = (.20, .315)
STATION_AHEAD_M = (.325, .47)

# Per wheel, from the confirmed stop: 2 pulses = 20 mm. More is real motion.
PTZ_JITTER_PULSES = 2


@dataclass(frozen=True)
class Snapshot:
    now: float
    serial_state: str
    capability: bool
    encoder: tuple | None
    telemetry: tuple | None
    stop_done_at: float | None = None
    arm_done_at: float | None = None
    camera_ready: bool = False
    navigation_ready: bool = False
    fault: str | None = None

    def counts(self, age=.35):
        if self.encoder is None or not 0 <= self.now-self.encoder[0] <= age:
            return None
        values = tuple(self.encoder[1].get(k) for k in ('left_count', 'right_count'))
        return values if all(type(v) is int and v >= 0 for v in values) else None

    def stopped(self, since):
        if self.telemetry is None or not 0 <= self.now-self.telemetry[0] <= .35:
            return False
        stamp, data = self.telemetry
        return (stamp >= since and self.serial_state == 'LOCKED' and data.get('armed') is False
                and data.get('fault') == 'NONE' and data.get('left_pwm') == data.get('right_pwm') == 0)


class MissionManager:
    def __init__(self, motor, tasks, logger, *, meters_per_pulse, stop_stable_s=.5,
                 stop_timeout_s=3., arm_timeout_s=3., clearance_m=.05, dedup_m=.03, stop_tolerance_m=.025,
                 stop_acceptance_m=None, allow_ptz_encoder_drift=False, require_start_marker=False,
                 half_turn=None, turn_at_end=False, turn_advance_m=0., start_turn_advance_m=None,
                 return_to_start=False, start_gap_m=.28):
        self.motor, self.tasks, self.logger = motor, tasks, logger
        self.mpp = meters_per_pulse
        self.stop_stable_s, self.stop_timeout_s, self.arm_timeout_s = stop_stable_s, stop_timeout_s, arm_timeout_s
        self.clearance_m, self.dedup_m = clearance_m, dedup_m
        self.stop_tolerance_m = stop_tolerance_m
        self.allow_ptz_encoder_drift = allow_ptz_encoder_drift
        self.stop_acceptance_m = stop_tolerance_m if stop_acceptance_m is None else stop_acceptance_m
        if not self.stop_tolerance_m <= self.stop_acceptance_m <= .08:
            raise ValueError('Invalid station stop acceptance')
        self.ptz_jitter = None
        self.station_warnings = []
        self.relaxed_marker_count = 0
        self.state = State.IDLE
        self.id = uuid4().hex
        self.started = self.ended = None
        self.entered = 0.
        self.reason = None
        self.baseline = self.last_counts = None
        self.station = self.cluster = None
        self.served = []
        self.last_marker = None
        self.require_start_marker = require_start_marker
        self.start_marker_seen = False
        self.stop_sample = self.stable_since = None
        self.stop_requested_at = None
        self.resume_state = State.NAVIGATING
        self.arm_destination = State.NAVIGATING
        self.faults = self.recoveries = 0
        self.recovery_active = False
        self.manual_pose = None
        self.half_turn, self.turn_at_end = half_turn, turn_at_end
        self.turn_advance_m = turn_advance_m
        self.start_turn_advance_m = turn_advance_m if start_turn_advance_m is None else start_turn_advance_m
        # Inspection trip: the station to stop at, or None on the way home.
        self.inspection, self.inspect_target = False, None
        self.turn_only = False
        self.inspection_done = False
        self.half_turns = 0
        # The way back uses the same line. Its stations come in reverse order.
        self.return_to_start, self.start_gap_m = return_to_start, start_gap_m
        self.returning = self.home = False
        self.last_station_at = None
        self.returned = []
        self.return_origin = 0.
        self.start_bar_frames = self.station_bar_frames = 0
        self.start_at = None

    def emit(self, event, now, **fields):
        self.logger(dict(event=event, mission_id=self.id, monotonic_s=now,
                         mission_state=self.state.value, **fields))

    def transition(self, state, now, reason):
        old = self.state
        self.state, self.entered, self.reason = state, now, reason
        self.emit('mission_transition', now, previous=old.value, reason=reason)
        if state in TERMINAL:
            self.ended = now
            self.emit('mission_summary', now, **self.summary(now))

    def summary(self, now):
        return dict(duration_s=0. if self.started is None else (self.ended or now)-self.started,
                    distance_m=self.distance, stations_served=len(self.served), stations=list(self.served),
                    faults=self.faults, recoveries=self.recoveries, result=self.state.value, reason=self.reason,
                    half_turns=self.half_turns,returned_to_start=self.home,stations_passed_back=len(self.returned),
                    station_warnings=list(self.station_warnings),relaxed_marker_count=self.relaxed_marker_count)

    @property
    def distance(self):
        return 0. if self.baseline is None or self.last_counts is None else sum(
            a-b for a,b in zip(self.last_counts,self.baseline))*self.mpp/2

    @property
    def turning(self):
        """The car turns in place now, or has been cleared to do it next."""
        return (self.state in (State.TURNING, State.TURN_STOPPING)
                or (self.state in (State.PRECHECK, State.PREPARING_PTZ, State.ARMING) and self.arm_destination == State.TURNING))

    @property
    def leg_stations(self):
        return self.returned if self.returning else self.served

    @property
    def leaving_end(self):
        """The bars of END are still under or before the car."""
        return self.returning and not self.returned and self.distance-self.return_origin < END_BARS_M

    @property
    def approaching_start(self):
        return self.returning and len(self.returned) == len(RETURN_STATIONS_M)

    def pass_station(self, now):
        """Leave a station on the way back after the short stop, without a scan."""
        self.returned.append(self.station)
        self.start_bar_frames = self.station_bar_frames = 0
        self.arm_destination = State.STATION_EXIT
        self.transition(State.PRECHECK, now, 'return_station_passed')

    def count_missed_station(self, gap, now):
        """Keep the station number right on an inspection trip, by the distance to the previous one."""
        count = len(self.served)
        # Odd count: the pair partner is .42 m away. Even count: a curve of 1.2 to 1.55 m.
        if count and gap > (.65 if count % 2 else 1.60) and count < STATIONS-1:
            missed = f'S{count+1:02d}'
            self.served.append(missed)
            self.emit('inspection_station_missed', now, station_id=missed, gap_m=gap)

    def return_station(self, position, now):
        """Name a station by the distance since the previous one, so a missed pair cannot shift the count.

        Two stations share each straight, .40 m apart. A curve lies between the
        pairs; its measured length varies by up to .2 m with the path the car took.
        """
        previous = len(self.returned)-1
        base = self.return_origin if self.last_station_at is None else self.last_station_at
        gap = position-base
        self.last_station_at = position
        start = 0. if previous < 0 else RETURN_STATIONS_M[previous]
        options = range(previous+1,len(RETURN_STATIONS_M))
        if previous >= 0 and previous % 2 == 0:
            # The second station of the pair, or a curve was passed in between.
            options = [previous+1] if gap < .65 else [i for i in options if i > previous+1]
        index = min(options,key=lambda i: abs(RETURN_STATIONS_M[i]-start-gap),default=previous+1)
        name = lambda i: f'S{len(RETURN_STATIONS_M)-i:02d}'
        if index > previous+1:
            missed = [name(i) for i in range(previous+1,index)]
            self.emit('return_station_missed', now, stations=missed, position_m=position-self.return_origin)
            self.returned += missed
        return name(index)

    def begin_return(self, now):
        self.returning, self.returned = True, []
        self.last_station_at = None
        # Moves made while turning do not count as route distance.
        self.return_origin, self.last_marker = self.distance-self.half_turn.progress_m, None
        self.station = self.cluster = None
        self.arm_destination = State.NAVIGATING
        self.transition(State.PRECHECK, now, 'return_started')

    def precheck_blocker(self, s, *, turn=False):
        if self.motor.blocked():
            return 'Chờ hoàn tất lệnh dừng.'
        if s.fault or s.serial_state != 'LOCKED' or not s.capability:
            return 'Chờ ESP32 khóa bánh và xác nhận chế độ mission.'
        if s.counts() is None:
            return 'Chờ dữ liệu encoder mới.'
        if not s.stopped(0):
            return 'Chờ ESP32 xác nhận xe đứng yên.'
        if not s.camera_ready:
            return 'Chờ ảnh mới từ camera dò line.'
        if not s.navigation_ready and not turn:
            return 'Chờ nhận diện đường đi. Căn vạch đen dọc vào giữa ảnh camera dò đường, tránh để vạch ngang START che đường.'
        if not getattr(self.tasks, 'ready_for_drive', True):
            ptz = getattr(self.tasks, 'last_status', None) or {}
            state = ptz.get('ptz_state')
            if state:
                return (f"PTZ chưa sẵn sàng: trạng thái {state}, MIN={ptz.get('z_min','?')}, "
                        f"MAX={ptz.get('z_max','?')}, ổn định={ptz.get('stable','?')}.")
            return 'Chưa nhận được trạng thái PTZ hợp lệ.'
        return None

    def start(self, now, inspect_target=None):
        if self.state != State.IDLE:
            return False
        self.started = now
        self.inspection, self.inspect_target = inspect_target is not None, inspect_target
        self.transition(State.PRECHECK, now, 'operator_start')
        return True

    @property
    def next_targets(self):
        """Stations that can still be reached without driving the loop again."""
        if self.state != State.INSPECTING:
            return []
        return list(range(len(self.served)+2,STATIONS+1))

    def leave_inspection(self, now, target=None):
        """Continue to a later station, or home through END when `target` is None."""
        if self.state != State.INSPECTING or (target is not None and target not in self.next_targets):
            return False
        if not self.tasks.end_inspection():
            return False
        self.inspect_target = target
        self.emit('inspection_leave', now, station_id=self.station, target=target)
        return True

    def arrive(self, now):
        """A confirmed stop at a station on the way out."""
        if not self.inspection:
            self.begin_task(now)
        elif self.inspect_target is not None and self.inspect_target <= len(self.served)+1:
            # A missed target is behind the car: stop here; the page names this station.
            self.tasks.start_inspection(self.station, now)
            self.transition(State.INSPECTING, now, 'inspection_started')
        else:
            self.served.append(self.station)
            self.arm_destination = State.STATION_EXIT
            self.transition(State.PRECHECK, now, 'inspection_station_passed')

    def turn_blocker(self, s):
        if self.half_turn is None or not getattr(self.motor, 'turn_ready', False):
            return 'ESP32 chưa có firmware quay đầu (6.3.0).'
        if self.state != State.IDLE:
            return 'Chỉ quay đầu khi xe đang chờ lệnh.'
        return self.precheck_blocker(s, turn=True)

    def start_turn(self, s):
        """Turn in place on operator request, without an inspection route."""
        if self.turn_blocker(s):
            return False
        self.started, self.turn_only = s.now, True
        self.half_turn.reset(self.turn_advance_m)
        self.arm_destination = State.TURNING
        self.transition(State.PRECHECK, s.now, 'operator_turn')
        return True

    def finish(self, now, reason):
        if getattr(self.tasks, 'hold_pose', False):
            self.tasks.start_finish(now)
            self.transition(State.END_TASK, now, 'end_park_ptz')
        else:
            self.transition(State.COMPLETED, now, reason)

    def reset_ptz_blocker(self, s):
        if self.state != State.IDLE:
            return 'Chỉ khôi phục PTZ khi chuyến ở IDLE.'
        if self.motor.blocked():
            return 'Đang chờ hoàn tất lệnh dừng.'
        if not s.capability:
            return 'ESP32 chưa xác nhận chế độ mission.'
        if s.counts() is None:
            return 'Chưa có encoder mới.'
        if not s.stopped(0):
            return 'ESP32 chưa xác nhận xe đứng yên và khóa bánh.'
        task_blocker = getattr(self.tasks, 'reset_blocker', None)
        if task_blocker:
            return task_blocker(s.now)
        if not getattr(self.tasks, 'can_reset', lambda _: False)(s.now):
            return 'PTZ chưa xác nhận điều kiện khôi phục.'
        return None

    def reset_ptz(self, s, pose=None):
        if self.reset_ptz_blocker(s):
            return False
        self.manual_pose = pose
        self.request_stop(State.RESET_STOPPING, s.now, 'operator_reset')
        return True

    def request_stop(self, state, now, reason, emergency=False):
        self.motor.stop(reason, emergency=emergency)
        self.motor.disable()
        self.stop_requested_at = now
        self.stop_sample = self.stable_since = None
        self.transition(state, now, reason)

    def fault(self, now, reason, emergency=False):
        if self.state in TERMINAL:
            return
        if self.state == State.STATION_TASK and reason != 'station_task_failed':
            self.emit('station_task_end',now,station_id=self.station,result='CANCELLED',reason=reason)
        self.tasks.cancel_task()
        self.faults += 1
        self.request_stop(State.FAULT_STOP, now, reason, emergency)

    def abort(self, now, emergency=False):
        if self.state not in TERMINAL:
            if self.state == State.STATION_TASK:
                self.emit('station_task_end',now,station_id=self.station,result='CANCELLED',reason='operator_abort')
            self.tasks.cancel_task()
            self.request_stop(State.ABORTED, now, 'emergency_stop' if emergency else 'operator_abort', emergency)

    def pause(self, now):
        if self.turning:
            # A half turn has no safe place to continue from.
            self.abort(now)
            return True
        if self.state not in (State.PRECHECK, State.ARMING, State.NAVIGATING, State.STATION_STOPPING, State.STATION_TASK, State.STATION_EXIT):
            return False
        self.resume_state = (State.STATION_TASK if self.state in (State.STATION_STOPPING, State.STATION_TASK)
                             else State.STATION_EXIT if self.state == State.STATION_EXIT or self.arm_destination == State.STATION_EXIT
                             else State.NAVIGATING)
        if self.state == State.STATION_TASK:
            self.emit('station_task_end',now,station_id=self.station,result='CANCELLED',reason='operator_pause')
        self.tasks.cancel_task()
        self.request_stop(State.PAUSED, now, 'operator_pause')
        return True

    def resume(self, snapshot):
        if self.state != State.PAUSED or not self.confirm_stopped(snapshot):
            return False
        if self.resume_state == State.STATION_TASK:
            if self.returning:
                self.pass_station(snapshot.now)
                return True
            if not getattr(self.tasks, 'can_start_task', True):
                return False
            self.arrive(snapshot.now)
        else:
            self.arm_destination = self.resume_state
            self.transition(State.PRECHECK, snapshot.now, 'operator_resume')
        return True

    def confirm_stopped(self, s):
        counts = s.counts()
        if (counts is None or s.stop_done_at is None or s.stop_done_at < self.entered
                or not s.stopped(s.stop_done_at) or s.encoder[0] < s.stop_done_at):
            self.stop_sample = self.stable_since = None
            return False
        if self.stop_sample is None or counts != self.stop_sample[1]:
            self.stop_sample, self.stable_since = (s.encoder[0], counts), s.encoder[0]
        return s.encoder[0]-self.stable_since >= self.stop_stable_s

    def stopped_for_ptz(self, s):
        counts = s.counts()
        since = 0 if self.state == State.PREPARING_PTZ else s.stop_done_at
        if self.stop_sample is None or counts is None or since is None or not s.stopped(since):
            return False
        # Pan vibration can toggle one encoder slot while the wheels are locked.
        # Always compare with the original stop, so small steps cannot add up.
        delta = tuple(a-b for a,b in zip(counts,self.stop_sample[1]))
        if any(delta) and self.ptz_jitter != (self.stop_sample[1],delta):
            self.ptz_jitter = (self.stop_sample[1],delta)
            self.emit('ptz_encoder_jitter', s.now, station_id=self.station, stop_counts=self.stop_sample[1],
                      delta=delta, limit=PTZ_JITTER_PULSES)
        return self.allow_ptz_encoder_drift or all(0 <= d <= PTZ_JITTER_PULSES for d in delta)

    def begin_task(self, now):
        self.tasks.start_task(self.station, now)
        self.transition(State.STATION_TASK, now, 'stop_confirmed')
        self.emit('station_task_start', now, station_id=self.station, cluster_id=self.cluster)

    def marker(self, event, s):
        if not event or event.get('event') != 'marker_observed' or self.state not in MOVING:
            return
        kind = event.get('kind')
        event_counts = event.get('encoder_counts')
        relative = event.get('last_bar_relative_m')
        if not isinstance(relative,(int,float)) or not isfinite(relative):
            self.fault(s.now,'invalid_marker_position')
            return
        distance = self.distance
        if (self.baseline is not None and isinstance(event_counts,(list,tuple)) and len(event_counts) == 2
                and all(type(v) is int for v in event_counts)):
            distance = sum(a-b for a,b in zip(event_counts,self.baseline))*self.mpp/2
        last = distance + relative
        if self.returning:
            if (kind != 'STATION' or last-self.return_origin < END_BARS_M or self.approaching_start):
                self.emit('return_marker_ignored', s.now, marker_type=kind, position_m=last-self.return_origin)
                return
        if self.last_marker is not None and abs(last-self.last_marker) <= self.dedup_m:
            return
        if self.inspection and not self.returning and kind == 'STATION' and self.last_marker is not None:
            self.count_missed_station(last-self.last_marker, s.now)
        self.last_marker = last
        self.cluster = f'{self.id}:{round(last*1000)}'
        if event.get('classification_quality') == 'RELAXED_SECONDARY_SUPPORT':
            self.relaxed_marker_count += 1
        if kind == 'STATION':
            self.station = self.return_station(last, s.now) if self.returning else f'S{len(self.served)+1:02d}'
        self.emit('mission_marker', s.now, marker_type=kind, cluster_id=self.cluster,
                  station_id=self.station if kind == 'STATION' else None, marker=event)
        if kind == 'START':
            self.start_marker_seen = True
            return
        if self.require_start_marker and not self.start_marker_seen and kind in ('STATION', 'END'):
            self.fault(s.now, 'missing_start_marker')
            return
        if kind not in ('STATION', 'END'):
            return
        self.request_stop(State.STATION_STOPPING if kind == 'STATION' else State.END_STOPPING, s.now, 'marker_stop')

    def tick(self, s, marker=None, *, clearance=False, turn_view=None, line_heading=None, bars_ahead=()):
        if self.state == State.IDLE or self.state in TERMINAL:
            return
        now = s.now
        counts = s.counts()
        if counts is not None:
            if self.last_counts is not None and any(a<b for a,b in zip(counts,self.last_counts)):
                self.fault(now, 'encoder_counter_regression')
                return
            if self.state in (State.TURNING, State.TURN_STOPPING) and self.last_counts is not None and self.baseline is not None:
                # Turning in place is not distance along the route.
                self.baseline = tuple(b+a-c for a,b,c in zip(counts,self.baseline,self.last_counts))
            self.last_counts = counts
            if self.baseline is None:
                self.baseline = counts
        if s.fault or s.serial_state == 'FAULT' or (self.state != State.PRECHECK and s.serial_state == 'DISCONNECTED'):
            self.fault(now, s.fault or 'serial_'+s.serial_state.lower())
            return
        if self.state == State.PRECHECK:
            if self.motor.blocked():
                return
            # The half turn has just confirmed the direction; bars may cover the line.
            blocker = self.precheck_blocker(s, turn=self.turning or (self.returning and not self.returned))
            if blocker is None:
                if getattr(self.tasks, 'needs_prepare', False):
                    self.stop_sample = (now, counts)
                    self.tasks.start_prepare(now)
                    self.transition(State.PREPARING_PTZ, now, 'prepare_mission_pose')
                    return
                self.motor.enable(now)
                if self.motor.arm():
                    self.transition(State.ARMING, now, 'precheck_passed')
                elif not self.motor.blocked():
                    self.fault(now, 'arm_request_rejected')
            elif now-self.entered > self.arm_timeout_s:
                self.emit('mission_precheck_blocked', now, reason=blocker)
                self.fault(now, 'precheck_timeout')
        elif self.state == State.ARMING:
            # ARM can take most of the local permit lease to ACK. Keep the
            # permit fresh while waiting, otherwise the serial worker may
            # correctly trip local_interlock before the first PWM arrives.
            self.motor.enable(now)
            if not s.camera_ready or counts is None:
                self.fault(now, 'arming_evidence_lost')
            elif s.serial_state == 'ARMED' and s.arm_done_at is not None and s.arm_done_at >= self.entered:
                self.transition(self.arm_destination, now, 'arm_confirmed')
            elif now-self.entered > self.arm_timeout_s:
                self.fault(now, 'arm_timeout')
            else:
                self.motor.enable(now)
        elif self.state == State.RESET_STOPPING:
            if self.confirm_stopped(s):
                if not self.tasks.can_reset(now):
                    self.fault(now, 'ptz_reset_not_ready')
                else:
                    if self.manual_pose is None:
                        self.tasks.start_reset(now)
                    else:
                        self.tasks.start_manual_pose(now, self.manual_pose)
                    self.transition(State.RESETTING_PTZ, now, 'ptz_reset_started')
            elif now-self.entered > self.stop_timeout_s:
                self.fault(now, 'stop_confirmation_timeout')
        elif self.state in (State.STATION_STOPPING, State.END_STOPPING, State.PAUSED):
            if self.confirm_stopped(s):
                if self.state == State.PAUSED:
                    return
                error = self.distance-self.last_marker
                within_tolerance = abs(error) <= self.stop_tolerance_m
                accepted = abs(error) <= self.stop_acceptance_m
                self.emit('marker_stop_confirmed', now, cluster_id=self.cluster, encoder_counts=counts,
                          station_id=self.station if self.state == State.STATION_STOPPING else None,
                          estimated_stop_error_m=error, within_tolerance=within_tolerance, mission_accepted=accepted,pwm=[0,0])
                if not accepted:
                    self.fault(now, 'marker_stop_error')
                    return
                if not within_tolerance:
                    warning = dict(station_id=self.station if self.state == State.STATION_STOPPING else 'END',
                                   estimated_stop_error_m=error,reason='stop_position_outside_nominal_tolerance')
                    self.station_warnings.append(warning)
                    self.emit('mission_station_warning',now,**warning)
                if self.state == State.END_STOPPING:
                    self.home = self.returning
                    self.inspection_done = True
                    if not self.turn_at_end or self.half_turn is None:
                        self.finish(now, 'end_confirmed')
                    elif not getattr(self.motor, 'turn_ready', False):
                        self.emit('half_turn_skipped', now, reason='firmware_without_half_turn')
                        self.finish(now, 'end_confirmed')
                    else:
                        # The PTZ still holds its pose here; the ESP32 needs that to arm.
                        # `error` is how far the axle stopped past the last bar.
                        self.half_turn.reset(min(.25,max(0.,(self.start_turn_advance_m if self.returning else self.turn_advance_m)-error)),line_heading or 0.,
                                             bars_only=not self.returning)
                        self.emit('half_turn_planned', now, stop_error_m=error, line_heading_known=line_heading is not None,
                                  **self.half_turn.status)
                        self.arm_destination = State.TURNING
                        self.transition(State.PRECHECK, now, 'end_turn')
                elif self.returning:
                    self.pass_station(now)
                else:
                    self.arrive(now)
            elif now-self.entered > self.stop_timeout_s:
                self.fault(now, 'stop_confirmation_timeout')
        elif self.state == State.TURNING:
            if s.serial_state != 'ARMED' or counts is None or not s.camera_ready:
                self.fault(now, 'motion_evidence_lost')
        elif self.state == State.TURN_STOPPING:
            if self.confirm_stopped(s):
                verdict = self.half_turn.verify(turn_view) if s.camera_ready else 'WAIT'
                if verdict != 'WAIT':
                    self.emit('half_turn_checked', now, verdict=verdict, **self.half_turn.status)
                if verdict == 'OK':
                    go_back = self.return_to_start and self.served and not self.turn_only and not self.returning
                    # At START a sidestep would carry the car past the bar of the next departure.
                    if go_back and self.half_turn.recenter():
                        self.emit('half_turn_sidestep', now, **self.half_turn.status)
                        self.transition(State.PRECHECK, now, 'turn_sidestep')
                        return
                    self.half_turns += 1
                    if go_back:
                        self.begin_return(now)
                    else:
                        self.finish(now, 'turn_confirmed')
                elif verdict == 'RETRY':
                    self.transition(State.PRECHECK, now, 'turn_retry')
                elif verdict == 'FAILED':
                    self.fault(now, 'turn_line_not_centered')
            if self.state == State.TURN_STOPPING and now-self.entered > self.stop_timeout_s+2.:
                self.fault(now, 'stop_confirmation_timeout')
        elif self.state in (State.PREPARING_PTZ, State.END_TASK, State.RESETTING_PTZ):
            if not self.stopped_for_ptz(s):
                self.fault(now, 'ptz_motion_or_telemetry_invalid')
                return
            result = self.tasks.poll_status(now)
            if result not in ('RUNNING','COMPLETED'):
                self.fault(now, 'mission_ptz_failed')
            elif result == 'COMPLETED':
                self.tasks.cancel_task()
                if self.state == State.END_TASK:
                    self.transition(State.COMPLETED, now, 'end_ptz_parked')
                elif self.state == State.RESETTING_PTZ:
                    self.baseline = self.last_counts = None
                    self.stop_sample = self.stable_since = None
                    self.transition(State.IDLE, now, 'ptz_reset_complete')
                else:
                    self.transition(State.PRECHECK, now, 'mission_pose_held')
        elif self.state == State.INSPECTING:
            if not self.stopped_for_ptz(s):
                self.fault(now, 'station_motion_or_telemetry_invalid')
                return
            result = self.tasks.poll_status(now)
            if result == 'COMPLETED':
                self.served.append(self.station)
                self.tasks.cancel_task()
                self.arm_destination = State.STATION_EXIT
                self.transition(State.PRECHECK, now, 'inspection_finished')
            elif result != 'RUNNING':
                self.fault(now, 'inspection_ptz_failed')
        elif self.state == State.STATION_TASK:
            if not self.stopped_for_ptz(s):
                self.fault(now, 'station_motion_or_telemetry_invalid')
                return
            result = self.tasks.poll_status(now)
            if result not in ('RUNNING','COMPLETED'):
                self.emit('station_task_end', now, station_id=self.station, result=result)
                self.fault(now, 'station_task_failed')
            elif result == 'COMPLETED':
                self.emit('station_task_end', now, station_id=self.station, result=result)
                self.served.append(self.station)
                self.tasks.cancel_task()
                self.arm_destination = State.STATION_EXIT
                self.transition(State.PRECHECK, now, 'task_completed')
        elif self.state in MOVING:
            if s.serial_state != 'ARMED' or counts is None or not s.camera_ready:
                self.fault(now, 'motion_evidence_lost')
                return
            self.marker(marker, s)
            if self.state in MOVING and self.returning and len(self.returned) >= len(RETURN_STATIONS_M)-1:
                self.watch_start(s, bars_ahead)
            if self.state == State.STATION_EXIT and clearance and self.distance-self.last_marker >= self.clearance_m:
                self.transition(State.NAVIGATING, now, 'station_cleared')

    def watch_start(self, s, bars_ahead):
        """Stop at START. The line ends just behind its bar, so no clear line confirms it.

        `bars_ahead` holds the positions of supported bars relative to the axle.
        """
        travelled = self.distance-self.last_marker
        positions = [travelled+v for v in bars_ahead]
        near = [p for p in positions if START_AHEAD_M[0] <= p <= START_AHEAD_M[1]]
        if any(STATION_AHEAD_M[0] <= p <= STATION_AHEAD_M[1] for p in positions):
            self.station_bar_frames += 1
        elif near:
            self.start_bar_frames += 1
            self.start_at = near[0]
        seen = self.start_bar_frames >= 3 and self.station_bar_frames < 3
        if not self.approaching_start:
            # A single bar .27 m behind "S02" can only be START: S02 itself was missed.
            if len(self.returned) == len(RETURN_STATIONS_M)-1 and seen:
                self.emit('return_station_missed', s.now, stations=['S02'], position_m=self.distance-self.return_origin)
                self.returned.append('S01')
            return
        if travelled < (self.start_at if seen else self.start_gap_m)-.02:
            return
        if not seen:
            self.fault(s.now, 'return_start_not_seen')
            return
        self.last_marker += self.start_at
        self.cluster = f'{self.id}:{round(self.last_marker*1000)}'
        self.emit('mission_marker', s.now, marker_type='START', cluster_id=self.cluster, station_id=None,
                  marker=dict(kind='START',source='RETURN',bar_frames=self.start_bar_frames,ahead_m=self.start_at))
        self.station = None
        self.request_stop(State.END_STOPPING, s.now, 'marker_stop')

    def drive_turn(self, s, view, frame_id, timestamp, now):
        """Advance the half turn by one camera frame and return the requested duty."""
        if self.state != State.TURNING or self.motor.blocked():
            return (0, 0)
        step = self.half_turn.plan(now, s.encoder, view)
        if step.reason:
            self.emit('half_turn_failed', now, reason=step.reason, **self.half_turn.status)
            self.fault(now, step.reason)
        elif step.done:
            self.emit('half_turn_line_reached', now, **self.half_turn.status)
            self.request_stop(State.TURN_STOPPING, now, 'turn_stop')
        else:
            self.motor.enable(now)
            if self.motor.publish_turn(frame_id, timestamp, step.duty, now):
                return step.duty
            if not self.motor.blocked():
                self.fault(now, getattr(self.motor,'last_rejection',None) or 'motion_rejected')
        return (0, 0)

    def publish(self, decision, frame_id, timestamp, now):
        if self.state not in MOVING or self.motor.blocked():
            return False
        if decision.stop_reason or not any(decision.target_pwm):
            self.fault(now, decision.stop_reason or 'zero_setpoint')
            return False
        fallback = getattr(decision,'state','') in ('ARC_FALLBACK','VISION_REACQUIRE','STRAIGHT_MARKER_FALLBACK')
        self.motor.enable(now)
        if not self.motor.publish(frame_id, timestamp, decision.target_pwm, now, decision.motion_valid_until):
            if not self.motor.blocked():
                reason = getattr(self.motor,'last_rejection',None) or 'motion_rejected'
                self.emit('mission_motion_rejected',now,frame_id=frame_id,frame_age_ms=round((now-timestamp)*1000,2),
                          pwm=list(decision.target_pwm),reason=reason)
                self.fault(now, reason)
            return False
        if fallback and not self.recovery_active:
            self.recoveries += 1
            self.emit('mission_recovery',now,frame_id=frame_id,navigation_state=decision.state)
        self.recovery_active = fallback
        return True
