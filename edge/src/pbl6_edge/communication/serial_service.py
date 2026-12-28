"""Phase 5: a single in-flight V1 transaction and one latest-motion slot."""

from dataclasses import dataclass
from enum import Enum
from math import isfinite
import secrets
from threading import Event, Lock, Thread
from time import monotonic

from .frame import Frame, FrameReader, MAX_ID, encode
from .ports import SerialTransport
from ..safety.ports import SafetyManager


LIFTED_PWM_LIMIT = 200
LIFTED_PWM_PROFILE = "2"
FIELD_PWM_LIMIT = 255
FIELD_PWM_PROFILE = "5"
EXPERIMENTAL_PWM_PROFILE = "6"
MISSION_PWM_PROFILE = "7"
FIELD_PIVOT_REVERSE_PWM = 180
FIELD_PIVOT_FORWARD_PWM = 190
FIELD_PIVOT_LEASE_S = .100
FIELD_PIVOT_WINDOW_S = .300
TURN_REVERSE_PWM = 240
MANUAL_LEASE_S = .200
TURN_LEASE_S = .300


class SerialMode(str, Enum):
    SERIAL_MOCK = "SERIAL_MOCK"
    SERIAL_CONNECTED_SAFE = "SERIAL_CONNECTED_SAFE"
    BENCH_INTEGRATION = "BENCH_INTEGRATION"
    PTZ_MANUAL = "PTZ_MANUAL"
    PWM_LIFTED = "PWM_LIFTED"
    PWM_FIELD = "PWM_FIELD"


PWM_MODES = (SerialMode.PWM_LIFTED, SerialMode.PWM_FIELD)


class SerialState(str, Enum):
    DISCONNECTED = "DISCONNECTED"
    HANDSHAKE = "HANDSHAKE"
    LOCKED = "LOCKED"
    ARMED = "ARMED"
    FAULT = "FAULT"


@dataclass
class Transaction:
    frame: Frame
    sent: float
    acknowledged: bool = False
    retries: int = 0
    probe: bool = False


@dataclass(frozen=True)
class PwmSetpoint:
    frame_id: int
    timestamp: float
    duty: tuple[int, int]
    valid_until: float | None = None
    manual: bool = False


class SerialService:
    heartbeat_s = 0.10
    command_period_s = 0.05
    motion_age_s = 0.18
    telemetry_probe_s = 0.45
    telemetry_timeout_s = 0.8
    lease_ms = 200
    wheel_limit_mmps = 120

    def __init__(self, transport: SerialTransport, safety: SafetyManager, mode, *, logger=None,
                 session_factory=lambda: secrets.token_hex(8), ptz_channel=None, allow_pivot=False, allow_recovery=False,
                 require_manual_pwm=False, manual_reverse_limit=180, experimental_field=False, mission_field=False,
                 ptz_permit=None):
        self.ptz_channel = ptz_channel
        self.ptz_permit = ptz_permit or safety.permits_motion
        self.transport = transport
        self.safety = safety
        self.mode = SerialMode(mode)
        self.experimental_field = bool(experimental_field)
        self.mission_field = bool(mission_field)
        if self.experimental_field and self.mission_field:
            raise ValueError("Select a single FIELD capability")
        if (self.experimental_field or self.mission_field) and self.mode != SerialMode.PWM_FIELD:
            raise ValueError("Experimental capability requires FIELD")
        self.allow_pivot = allow_pivot and self.mode == SerialMode.PWM_FIELD
        self.allow_recovery = allow_recovery and self.mode == SerialMode.PWM_FIELD
        if type(manual_reverse_limit) is not int or not 1 <= manual_reverse_limit <= FIELD_PIVOT_REVERSE_PWM:
            raise ValueError("Invalid manual reverse PWM limit")
        self.require_manual_pwm = bool(require_manual_pwm)
        self.manual_reverse_limit = manual_reverse_limit
        self._confirmation = "FIELD" if self.mode == SerialMode.PWM_FIELD else "LIFTED"
        self.logger = logger or (lambda _event: None)
        self.session_factory = session_factory
        self.state = SerialState.DISCONNECTED
        self.telemetry = {}
        self.encoder = {}
        self._lock = Lock()
        self._motion = None
        self._recovery_id = None
        self._recovery_request = self._recovery_update = self._recovery_sent_frame = None
        self.recovery_status = {}
        self._action = None
        self._stop_reason = None
        self._stop_command = "STOP"
        self.last_motion_rejection = None
        self.last_stop_reason = None
        self._last_source = None
        self._sent_source = None
        self._sent_short_lease = False
        self._pending = None
        self._reader = FrameReader()
        self._session = None
        self._boot_id = None
        self._arm_token = None
        self._pwm_capable = False
        self._manual_pwm_capable = False
        self._turn_reverse = 0
        self._id = self._event_id = 0
        self._heartbeat_at = self._sent_motion_at = 0
        self._rx_bytes = self._rx_frames = 0
        self._next_open = self._heard = 0
        self._last_rx_at = self._probe_at = None
        self._exit = Event()
        self._thread = None

    def _log(self, **entry):
        self.logger({"serial_state": self.state.value, **entry})

    def arm(self, confirmation):
        with self._lock:
            if (confirmation != self._confirmation or self.mode in (SerialMode.SERIAL_CONNECTED_SAFE, SerialMode.PTZ_MANUAL)
                    or (self.mode in PWM_MODES and not self._pwm_capable)
                    or (self.require_manual_pwm and not self._manual_pwm_capable)
                    or self.state != SerialState.LOCKED or self._stop_reason is not None
                    or not self.safety.permits_motion()):
                return False
            self._action = "ARM_PWM" if self.mode in PWM_MODES else "ARM"
            return True

    @property
    def manual_pwm_capable(self):
        return self._manual_pwm_capable

    @property
    def turn_capable(self):
        """The firmware accepts enough reverse duty for an in-place half turn."""
        return self._manual_pwm_capable and self._turn_reverse >= TURN_REVERSE_PWM

    @property
    def pwm_capable(self):
        return self._pwm_capable

    def clear_fault(self):
        with self._lock:
            if self.state != SerialState.FAULT or self._stop_reason is not None:
                return False
            self._action = "CLEAR_FAULT"
            return True

    def stop(self, reason="operator", command="STOP"):
        if command not in ("STOP", "E_STOP", "DISARM"):
            raise ValueError("Invalid stop command")
        with self._lock:
            self._action = None
            self._motion = None
            self._recovery_id = self._recovery_request = self._recovery_update = None
            if self._stop_reason is None or command == "E_STOP":
                self._stop_reason, self._stop_command = reason, command

    def request_status(self):
        with self._lock:
            if self._action is None and self.state in (SerialState.LOCKED, SerialState.ARMED, SerialState.FAULT):
                self._action = "STATUS_REQUEST"

    @property
    def recovery_active(self):
        return self._recovery_id is not None

    def request_recovery(self, recovery_id, direction, frame_id, timestamp, now):
        with self._lock:
            if (not self.allow_recovery or not self._pwm_capable or self.state != SerialState.ARMED
                    or self._stop_reason is not None or self.recovery_active or direction not in (-1, 1)
                    or type(recovery_id) is not int or not 0 < recovery_id <= MAX_ID
                    or type(frame_id) is not int or not 0 < frame_id <= MAX_ID
                    or not 0 <= now - timestamp <= self.motion_age_s):
                return False
            self._motion = self._action = None
            self._recovery_id = recovery_id
            self._recovery_request = (frame_id, timestamp, direction)
            self._recovery_update = (frame_id, timestamp, 0, 0)
            self._recovery_sent_frame = None
            self.recovery_status = {"rid": recovery_id, "st": "REQUESTED", "dir": direction}
            return True

    def publish_recovery_vision(self, frame_id, timestamp, now, vision, steer):
        with self._lock:
            if (not self.recovery_active or self.state != SerialState.ARMED or self._stop_reason is not None
                    or not 0 <= now - timestamp <= self.motion_age_s or vision not in (0, 1, 2, 3)
                    or steer not in (-1, 0, 1) or frame_id <= self._recovery_update[0]
                    or timestamp <= self._recovery_update[1]):
                return False
            self._recovery_update = (frame_id, timestamp, vision, steer)
            return True

    def cancel_recovery(self):
        with self._lock:
            if not self.recovery_active:
                return False
            self._action = "RECOVERY_CANCEL"
            return True

    def publish(self, output, now):
        """Camera callers update a slot without performing serial I/O."""
        if self.mode in PWM_MODES:
            return False
        motion = output.command
        values = (motion.target_left_wheel_velocity, motion.target_right_wheel_velocity, motion.timestamp)
        if (not motion.valid or output.geometry.coordinate_space != "GROUND_SPACE"
                or not all(isfinite(value) for value in values)
                or not 0 <= now - motion.timestamp <= self.motion_age_s):
            if self.state == SerialState.ARMED:
                self.stop(motion.stop_reason or "invalid_motion")
            return False
        return self._publish_setpoint(motion)

    def publish_pwm(self, frame_id, timestamp, duty, now, *, valid_until=None):
        if self.mode not in PWM_MODES:
            self.last_motion_rejection = "wrong_mode"
            return False
        pwm_limit = FIELD_PWM_LIMIT if self.mode == SerialMode.PWM_FIELD else LIFTED_PWM_LIMIT
        valid_duty = (len(duty) == 2 and all(type(value) is int for value in duty))
        if valid_duty:
            low, high = min(duty), max(duty)
            valid_duty = (0 <= low <= high <= pwm_limit or
                          (self.allow_pivot and self._pwm_capable and low == -FIELD_PIVOT_REVERSE_PWM
                           and 180 <= high <= FIELD_PIVOT_FORWARD_PWM and valid_until is not None
                           and 0 < valid_until - now <= FIELD_PIVOT_LEASE_S))
        if not isfinite(timestamp) or not 0 <= now - timestamp <= self.motion_age_s:
            rejection = "stale_pwm_frame"
        elif valid_until is not None and (not isfinite(valid_until) or valid_until <= now):
            rejection = "pwm_deadline_expired"
        elif not valid_duty or not any(duty):
            rejection = "invalid_pwm_duty"
        else:
            rejection = None
        if rejection:
            self.last_motion_rejection = rejection
            self.stop("invalid_pwm")
            return False
        return self._publish_setpoint(PwmSetpoint(frame_id, timestamp, tuple(duty), valid_until))

    def publish_manual_pwm(self, frame_id, timestamp, duty, now, *, valid_until):
        """Publish signed manual wheel PWM only to explicitly capable FIELD firmware."""
        if (self.mode != SerialMode.PWM_FIELD or not self._manual_pwm_capable
                or len(duty) != 2 or any(type(value) is not int for value in duty)
                or any(value < -self.manual_reverse_limit or value > FIELD_PWM_LIMIT for value in duty)
                or not isfinite(timestamp) or not isfinite(valid_until)
                or not 0 <= now - timestamp <= self.motion_age_s
                or not 0 < valid_until - now <= self.lease_ms / 1000):
            self.stop("invalid_manual_pwm")
            return False
        return self._publish_setpoint(PwmSetpoint(frame_id, timestamp, tuple(duty), valid_until, True))

    def publish_turn_pwm(self, frame_id, timestamp, duty, now, *, valid_until):
        """Publish counter-rotating wheels, a straight advance, or a rest that keeps the ARM session."""
        # A rest needs no motor lease; the longer limit only covers a slow picture.
        lease_limit = MANUAL_LEASE_S if min(duty) > 0 else TURN_LEASE_S
        if (self.mode != SerialMode.PWM_FIELD or not self.turn_capable
                or len(duty) != 2 or any(type(value) is not int for value in duty)
                or any(abs(value) > TURN_REVERSE_PWM for value in duty)
                or (any(duty) and (duty[0]*duty[1] == 0 or max(duty) < 0))
                or not isfinite(timestamp) or not isfinite(valid_until)
                or not 0 <= now - timestamp <= self.motion_age_s
                or not 0 < valid_until - now <= lease_limit):
            self.last_motion_rejection = "invalid_turn_pwm"
            self.stop("invalid_turn_pwm")
            return False
        return self._publish_setpoint(PwmSetpoint(frame_id, timestamp, tuple(duty), valid_until, True))

    def _publish_setpoint(self, motion):
        with self._lock:
            if (self.state != SerialState.ARMED or self.mode == SerialMode.SERIAL_CONNECTED_SAFE
                    or self._stop_reason is not None or self.recovery_active):
                if self.state != SerialState.ARMED or self._stop_reason is not None:
                    self.last_motion_rejection = self._stop_reason or self.last_stop_reason or 'serial_not_armed'
                else:
                    self.last_motion_rejection = 'motion_owner_unavailable'
                return False
            key = (motion.frame_id, motion.timestamp)
            if self._last_source and (key[0] <= self._last_source[0] or key[1] <= self._last_source[1]):
                self._motion = self._action = None
                self._stop_reason = "stale_motion"
                self.last_motion_rejection = "stale_motion"
                return False
            self._last_source = key
            self._motion = motion
            self.last_motion_rejection = None
            return True

    def start(self):
        if self._thread is not None:
            raise RuntimeError("SerialService already started")
        self._exit.clear()
        self._thread = Thread(target=self._worker, name="pbl6-serial", daemon=True)
        self._thread.start()

    def close(self):
        if self._thread is not None:
            self._exit.set()
            self._thread.join(timeout=1)
            if self._thread.is_alive():
                raise RuntimeError("Serial worker did not stop")
            self._thread = None
        else:
            self._disconnect(monotonic(), "closed")

    def _worker(self):
        while not self._exit.is_set():
            self.step(monotonic())
            self._exit.wait(.01)
        self._disconnect(monotonic(), "closed")

    def _transmit(self, name, now, fields=None, *, probe=False):
        if self._id >= MAX_ID - 1:
            raise OSError("Serial sequence exhausted")
        self._id += 1
        frame = Frame(self._session, self._id, "CMD", name, fields or {})
        self.transport.send(encode(frame))
        self._pending = Transaction(frame, now, probe=probe)
        self._log(command=name, seq=frame.id)

    def _disconnect(self, now, reason):
        self.last_stop_reason = reason
        if self.ptz_channel is not None:
            self.ptz_channel.reset()
        telemetry_age = round(now - self._heard, 3) if self._boot_id is not None else None
        rx_silence = round(now - self._last_rx_at, 3) if self._last_rx_at is not None else None
        probe_sent = self._probe_at is not None
        if self._session is not None:
            try:
                self._transmit("STOP", now)
            except (OSError, ValueError):
                pass
        try:
            self.transport.close()
        except OSError:
            pass
        self.state = SerialState.DISCONNECTED
        self._pending = self._session = None
        self._pwm_capable = False
        self._manual_pwm_capable = False
        self._turn_reverse = 0
        self._sent_source = None
        self._sent_short_lease = False
        self._probe_at = self._last_rx_at = None
        self.telemetry, self.encoder = {}, {}
        with self._lock:
            self._action = self._motion = self._stop_reason = self._last_source = None
            self._recovery_id = self._recovery_request = self._recovery_update = None
        self._next_open = now + .5
        self._log(reason=reason, rx_bytes=self._rx_bytes, rx_frames=self._rx_frames,
                  telemetry_age_s=telemetry_age, rx_silence_s=rx_silence, status_probe_sent=probe_sent)

    def _event(self, frame, now):
        if frame.name == "BOOT_STATUS":
            if self._boot_id is not None and frame.payload.get("boot_id") != self._boot_id:
                raise OSError("MCU reboot")
            return
        if frame.session != self._session or frame.id <= self._event_id:
            return
        self._event_id = frame.id
        data = frame.payload
        if frame.name == "TELEMETRY":
            try:
                self.telemetry = {
                    "state": data["st"], "armed": data["ar"] == "1", "fault": data["fault"],
                    "left_target_mps": int(data["tl"]) / 1000, "right_target_mps": int(data["tr"]) / 1000,
                    "left_measured_abs_mps": int(data["ml"]) / 1000,
                    "right_measured_abs_mps": int(data["mr"]) / 1000,
                    "left_pwm": int(data["pl"]), "right_pwm": int(data["pr"]),
                    "heartbeat_age_ms": int(data["hb"]), "lease_remaining_ms": int(data["ms"]),
                }
            except (KeyError, ValueError):
                raise OSError("Invalid telemetry") from None
            self._heard = now
            if self._probe_at is not None:
                self._log(status_probe="telemetry_restored",
                          response_s=round(now - self._probe_at, 3), event_id=frame.id)
                self._probe_at = None
            self._log(telemetry=self.telemetry)
            if self.telemetry["fault"] != "NONE" and self.state in (SerialState.LOCKED, SerialState.ARMED):
                was_armed = self.state == SerialState.ARMED
                self.state = SerialState.FAULT
                if was_armed:
                    self.stop("mcu_fault")
            elif self.state == SerialState.ARMED and not self.telemetry["armed"]:
                self.state = SerialState.LOCKED
                self.stop("mcu_disarmed")
        elif frame.name == "ENCODER_STATUS":
            try:
                self.encoder = {"left_count": int(data["nl"]), "right_count": int(data["nr"]),
                                "left_distance_m": int(data["dl"]) / 1000, "right_distance_m": int(data["dr"]) / 1000,
                                "left_valid": data["vl"] == "1", "right_valid": data["vr"] == "1"}
            except (KeyError, ValueError):
                raise OSError("Invalid encoder telemetry") from None
            self._log(encoder=self.encoder)
        elif frame.name == "FAULT":
            self.state = SerialState.FAULT
            self.stop(data.get("reason", "fault"))
        elif frame.name == "ARM_STATUS":
            self._log(arm_status=data)
        elif frame.name in ("RECOVERY_STATUS", "RECOVERY_COMPLETE", "RECOVERY_FAILED"):
            try:
                recovery_id = int(data["rid"])
            except (KeyError, ValueError):
                raise OSError("Invalid recovery status") from None
            self._log(recovery_event=frame.name, recovery_status=data)
            with self._lock:
                if recovery_id != self._recovery_id:
                    return
                self.recovery_status = data
                if frame.name in ("RECOVERY_COMPLETE", "RECOVERY_FAILED"):
                    if self._recovery_update is not None:
                        self._last_source = self._recovery_update[:2]
                    self._recovery_id = self._recovery_request = self._recovery_update = None
                    self._motion = None
                    self._sent_motion_at = now
            if frame.name == "RECOVERY_FAILED":
                self.state = SerialState.FAULT
                self.stop(data.get("why", "recovery_failed"))

    def _receive(self, frame, now):
        if frame.kind == "EVENT":
            self._event(frame, now)
            return
        pending = self._pending
        if (pending is None or frame.session != self._session or
                (frame.id, frame.name) != (pending.frame.id, pending.frame.name)
                or frame.payload.get("command_id") != str(frame.id)):
            return
        name = frame.name
        if frame.kind == "ACK":
            pending.acknowledged = True
            self._log(ack=name, seq=frame.id)
            return
        if frame.kind == "ERR":
            self._pending = None
            reason = frame.payload.get("code")
            self._log(nack=name, seq=frame.id, reason=reason)
            if reason == "SESSION":
                raise OSError("MCU session lost")
            if name == "HELLO":
                raise OSError("Handshake refused")
            if name.startswith("RECOVERY_"):
                self.stop("recovery_rejected")
                return
            if name in ("SET_WHEEL_SPEED", "SET_WHEEL_PWM", "SET_MANUAL_PWM", "HEARTBEAT", "STOP", "E_STOP", "DISARM"):
                self.state = SerialState.FAULT
                if name in ("SET_WHEEL_SPEED", "SET_WHEEL_PWM", "SET_MANUAL_PWM", "HEARTBEAT"):
                    self.stop("command_rejected")
            return
        if frame.kind != "DONE" or not pending.acknowledged:
            return
        self._pending = None
        if name == "HELLO":
            fields = frame.payload
            if (fields.get("profile") != "PHASE5" or not fields.get("boot_id") or not fields.get("arm_token")
                    or fields.get("bench") not in ("0", "1") or fields.get("cal") not in ("0", "1")):
                raise OSError("Peer is not Phase 5")
            self._boot_id, self._arm_token = fields["boot_id"], fields["arm_token"]
            field_firmware = fields.get("field") == "1"
            self._manual_pwm_capable = field_firmware and fields.get("manual_pwm") == "1"
            turn = fields.get("turn_rev", "0")
            self._turn_reverse = int(turn) if turn.isdecimal() else 0
            pwm_profile = (MISSION_PWM_PROFILE if self.mission_field else
                           EXPERIMENTAL_PWM_PROFILE if self.experimental_field else FIELD_PWM_PROFILE) if field_firmware else LIFTED_PWM_PROFILE
            pwm_limit = FIELD_PWM_LIMIT if field_firmware else LIFTED_PWM_LIMIT
            self._pwm_capable = (fields.get("ol") == pwm_profile
                                 and fields.get("pwm_max") == str(pwm_limit)
                                 and (self.mode not in PWM_MODES or
                                      field_firmware == (self.mode == SerialMode.PWM_FIELD)))
            self._heard = now
            self.state = SerialState.LOCKED
            self._log(done=name, seq=frame.id, boot_id=self._boot_id,
                      bench=fields["bench"] == "1", calibrated=fields["cal"] == "1",
                      pwm_capable=self._pwm_capable, manual_pwm_capable=self._manual_pwm_capable,
                      turn_reverse=self._turn_reverse, pwm_max=fields.get("pwm_max"), pwm_field=field_firmware,
                      firmware_profile=fields.get("profile"), open_loop_profile=fields.get("ol"))
            return
        self._log(done=name, seq=frame.id)
        if name in ("ARM", "ARM_PWM"):
            self.state = SerialState.ARMED
            self.last_stop_reason = None
            self._heartbeat_at = self._sent_motion_at = now
            self._sent_short_lease = False
            self.recovery_status = {}
        elif name == "CLEAR_FAULT":
            self.state = SerialState.LOCKED

    def step(self, now):
        """Drive one nonblocking worker iteration. Tests inject a monotonic clock."""
        try:
            if self.state == SerialState.DISCONNECTED:
                if now < self._next_open:
                    return
                self.transport.open()
                self._session = self.session_factory()
                self._id = self._event_id = 0
                self._rx_bytes = self._rx_frames = 0
                self._boot_id = self._arm_token = None
                self._reader = FrameReader()
                self.state = SerialState.HANDSHAKE
                self._transmit("HELLO", now)
            chunk = self.transport.receive(0)
            if chunk:
                self._last_rx_at = now
            self._rx_bytes += len(chunk)
            for byte in chunk:
                if self.ptz_channel is not None and not self.ptz_channel.vehicle(byte):
                    continue
                frame = self._reader.feed(byte)
                if frame:
                    self._rx_frames += 1
                    self._receive(frame, now)
            telemetry_age = now - self._heard
            if (self.state in (SerialState.ARMED, SerialState.LOCKED, SerialState.FAULT)
                    and telemetry_age >= self.telemetry_timeout_s):
                raise OSError("Telemetry timeout")
            if self.state == SerialState.ARMED and not self.safety.permits_motion():
                self.stop("local_interlock")
            with self._lock:
                stop = self._stop_reason if self.state != SerialState.HANDSHAKE else None
                stop_command = self._stop_command
                if stop:
                    self._stop_reason = None
                    self._action = self._motion = None
                motion = self._motion
                recovery_id = self._recovery_id
                recovery_request = self._recovery_request
                recovery_update = self._recovery_update
            if stop:
                self.last_stop_reason = stop
                self._log(reason=stop)
                if stop_command == "E_STOP":
                    self.state = SerialState.FAULT
                elif self.state != SerialState.FAULT:
                    self.state = SerialState.LOCKED
                self._transmit(stop_command, now)
                return
            if self.ptz_channel is not None and self.state != SerialState.HANDSHAKE:
                raw = self.ptz_channel.take(now, priority_only=True)
                if raw:
                    self.transport.send(raw)
            if self.state == SerialState.ARMED and recovery_id is not None:
                if recovery_update is None or now - recovery_update[1] > self.motion_age_s:
                    self.stop("recovery_vision_timeout")
                    return
            if self.state == SerialState.ARMED and recovery_id is None and (
                (motion is None and now - self._sent_motion_at > self.motion_age_s)
                or (motion is not None and now - motion.timestamp > self.motion_age_s)
                or (isinstance(motion, PwmSetpoint) and motion.valid_until is not None
                    and now >= motion.valid_until)
            ):
                self.stop("motion_timeout")
                return
            if self._pending is not None:
                tx = self._pending
                if tx.probe:
                    if now - tx.sent >= .3:
                        self._pending = None
                        self._log(status_probe="reply_missing", ack_received=tx.acknowledged)
                    return
                if now - tx.sent >= .3:
                    if tx.frame.name in ("HELLO", "STOP", "E_STOP", "DISARM") and not tx.acknowledged and tx.retries < 2:
                        self.transport.send(encode(tx.frame))
                        tx.sent, tx.retries = now, tx.retries + 1
                    else:
                        raise OSError("ACK/DONE deadline")
                return
            with self._lock:
                action, self._action = self._action, None
            if action in ("ARM", "ARM_PWM") and self.state == SerialState.LOCKED and self.safety.permits_motion():
                self._transmit(action, now, {"confirm": self._confirmation, "boot_id": self._boot_id,
                                             "arm_token": self._arm_token})
            elif action == "CLEAR_FAULT" and self.state == SerialState.FAULT:
                self._transmit(action, now)
            elif action == "STATUS_REQUEST":
                self._transmit(action, now)
            elif action == "RECOVERY_CANCEL" and recovery_id is not None:
                self._transmit(action, now, {"rid": str(recovery_id)})
            elif (self.state in (SerialState.LOCKED, SerialState.FAULT)
                  and self._probe_at is None and telemetry_age >= self.telemetry_probe_s):
                self._transmit("STATUS_REQUEST", now, probe=True)
                self._probe_at = now
                self._log(status_probe="sent", telemetry_age_s=round(telemetry_age, 3))
            elif self.ptz_channel is not None and self.state == SerialState.LOCKED:
                raw = self.ptz_channel.take(
                    now, allow_motion=self.mode != SerialMode.SERIAL_CONNECTED_SAFE and self.ptz_permit())
                if raw:
                    self.transport.send(raw)
            elif self.state == SerialState.ARMED:
                if recovery_id is not None and recovery_request is not None:
                    frame_id, timestamp, direction = recovery_request
                    if now - timestamp > self.motion_age_s:
                        self.stop("recovery_request_stale")
                        return
                    self._transmit("RECOVERY_REQUEST", now, {"rid": str(recovery_id), "dir": str(direction),
                                   "frame": str(frame_id), "age": str(max(0, int((now - timestamp) * 1000)))})
                    with self._lock:
                        self._recovery_request = None
                        self._recovery_sent_frame = frame_id
                elif now - self._heartbeat_at >= self.heartbeat_s:
                    self._transmit("HEARTBEAT", now, {"motion_permit": "1"})
                    self._heartbeat_at = now
                elif recovery_id is not None:
                    frame_id, timestamp, vision, steer = recovery_update
                    if frame_id != self._recovery_sent_frame:
                        self._transmit("RECOVERY_VISION_UPDATE", now, {"rid": str(recovery_id), "frame": str(frame_id),
                                       "age": str(max(0, int((now - timestamp) * 1000))), "vis": str(vision), "steer": str(steer)})
                        self._recovery_sent_frame = frame_id
                elif (motion is not None and motion.frame_id != self._sent_source
                      and (now - self._sent_motion_at >= self.command_period_s
                           or (isinstance(motion, PwmSetpoint)
                               and (motion.valid_until is not None or self._sent_short_lease)))):
                    if self.mode in PWM_MODES:
                        left, right = motion.duty
                        lease_ms = self.lease_ms
                        if motion.valid_until is not None:
                            lease_ms = min(lease_ms, int((motion.valid_until - now) * 1000))
                            if lease_ms < 1:
                                self.stop("motion_timeout")
                                return
                        if motion.manual and min(motion.duty) >= 0:
                            lease_ms = min(lease_ms, int(MANUAL_LEASE_S * 1000))
                        self._log(frame_id=motion.frame_id, pwm=motion.duty)
                        command_name = "SET_MANUAL_PWM" if motion.manual else "SET_WHEEL_PWM"
                        self._transmit(command_name, now, {"left_pwm": str(left), "right_pwm": str(right),
                                                          "lease_ms": str(lease_ms)})
                        self._sent_source, self._sent_motion_at = motion.frame_id, now
                        self._sent_short_lease = motion.valid_until is not None
                        if self._sent_short_lease:
                            self._log(field_degraded_pwm_tx={"frame_id": motion.frame_id, "pwm": motion.duty,
                                                              "lease_ms": lease_ms})
                        return
                    left = motion.target_left_wheel_velocity * 1000
                    right = motion.target_right_wheel_velocity * 1000
                    ratio = max(1.0, abs(left) / self.wheel_limit_mmps, abs(right) / self.wheel_limit_mmps)
                    self._log(frame_id=motion.frame_id, motion=motion.command_state.value,
                              left_target_mps=left / ratio / 1000, right_target_mps=right / ratio / 1000)
                    self._transmit("SET_WHEEL_SPEED", now, {"left_mm_s": str(round(left / ratio)),
                                                           "right_mm_s": str(round(right / ratio)),
                                                           "lease_ms": str(self.lease_ms), "valid": "1"})
                    self._sent_motion_at = now
                    self._sent_source = motion.frame_id
        except (OSError, ValueError) as error:
            self._disconnect(now, str(error))
