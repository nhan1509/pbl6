"""In-memory V1 transport with an ESP32 clock and actuator disabled on faults."""

from collections import OrderedDict, deque
from dataclasses import replace
from itertools import count

from .frame import Frame, decode, encode
from .serial_service import (FIELD_PWM_LIMIT, FIELD_PWM_PROFILE, EXPERIMENTAL_PWM_PROFILE, MISSION_PWM_PROFILE, LIFTED_PWM_LIMIT, LIFTED_PWM_PROFILE,
                             FIELD_PIVOT_FORWARD_PWM, FIELD_PIVOT_REVERSE_PWM, FIELD_PIVOT_WINDOW_S)


class MotionMock:
    def __init__(self, clock, *, bench=True, calibrated=True, pwm_capable=False, pwm_field=False,
                 manual_pwm=False, experimental_field=False, mission_field=False,
                 turn=False):
        self.clock = clock
        self.bench = bench
        self.calibrated = calibrated
        self.pwm_capable = pwm_capable or pwm_field
        self.pwm_field = pwm_field
        self.experimental_field = experimental_field and pwm_field
        self.mission_field = mission_field and pwm_field
        self.manual_pwm = (manual_pwm or turn) and pwm_field
        self.turn = turn and pwm_field
        self.turn_until = None
        self.pwm_limit = FIELD_PWM_LIMIT if pwm_field else LIFTED_PWM_LIMIT
        self.field_until = None
        self.armed_at = None
        self.pwm_owner = None
        self.pwm_armed = False
        self.pwm = (0, 0)
        self.pivot_until = None
        self.pivot_side = None
        self.pivot_finished = False
        self.recovery = None
        self.connected = False
        self.available = True
        self.drop_replies = False
        self.periodic_telemetry = True
        self.status_telemetry = True
        self.inbox = deque(maxlen=32)
        self.commands = deque(maxlen=256)
        self.responses = OrderedDict()
        self.targets = (0, 0)
        self.encoder_counts = [0, 0]
        self.armed = False
        self.fault = None
        self.boot = 1
        self.session = None
        self.token = self.highest = 0
        self.next_event = count(1)
        self.lease_until = self.heartbeat_until = 0
        self._last_telemetry = self._last_update = clock()
        self._fractions = [0.0, 0.0]

    def open(self):
        if not self.available:
            raise OSError("Mock USB unavailable")
        self.connected = True
        self._event("BOOT_STATUS", {"boot_id": self._boot_id(), "profile": "PHASE5"})

    def close(self):
        if self.connected:
            if self.armed:
                self.fault = "USB_LOST"
            self._stop()
        self.connected = False
        self.session = None
        self.inbox.clear()

    def reboot(self):
        self.boot += 1
        self._stop()
        self.fault = self.session = None
        self.responses.clear()
        self.encoder_counts[:] = [0, 0]
        self._fractions[:] = [0, 0]
        self.next_event = count(1)
        self._event("BOOT_STATUS", {"boot_id": self._boot_id(), "profile": "PHASE5"})

    def encoder_fault(self):
        self._fail("ENCODER_IO")

    def _boot_id(self):
        return f"{self.boot:08X}"

    def _stop(self):
        self.armed = False
        self.pwm_armed = False
        self.pwm = (0, 0)
        self.pivot_until = None
        self.pivot_side = None
        self.pivot_finished = False
        self.turn_until = None
        self.recovery = None
        self.field_until = None
        self.armed_at = None
        self.pwm_owner = None
        self.targets = (0, 0)
        self.lease_until = self.heartbeat_until = 0

    def _fail(self, reason):
        self._stop()
        self.fault = reason
        self._event("FAULT", {"reason": reason})

    def _event(self, name, fields):
        self.inbox.append(encode(Frame(self.session or "0000000000000000", next(self.next_event), "EVENT",
                                       name, {key: str(value) for key, value in fields.items()})))

    def _telemetry(self, now):
        self._event("TELEMETRY", {"st": "FAULT" if self.fault else
                                 "RUNNING" if any(self.targets) or any(self.pwm) else
                                 "ARMED" if self.armed else "STOPPED",
                                 "ar": int(self.armed), "tl": self.targets[0], "tr": self.targets[1],
                                 "ml": abs(self.targets[0]), "mr": abs(self.targets[1]),
                                 "pl": self.pwm[0], "pr": self.pwm[1],
                                 "hb": max(0, int((now - self.heartbeat_until + .35) * 1000)) if self.armed else 0,
                                 "ms": max(0, int((self.lease_until - now) * 1000)),
                                 "fault": self.fault or "NONE"})
        self._event("ENCODER_STATUS", {"nl": self.encoder_counts[0], "nr": self.encoder_counts[1],
                                       "dl": round(self.encoder_counts[0] * 10.21),
                                       "dr": round(self.encoder_counts[1] * 10.21), "vl": 1, "vr": 1})

    def tick(self):
        if not self.available:
            self.close()
            raise OSError("Mock USB disconnected")
        now = self.clock()
        if self.armed and now >= self.heartbeat_until:
            self._fail("HEARTBEAT_LOST")
        elif self.field_until is not None and self.recovery is None and now >= self.field_until:
            self._fail("MANUAL_LIMIT" if self.pwm_owner == "manual" else "FIELD_LIMIT")
        elif self.armed and self.lease_until and now >= self.lease_until:
            self._fail("LEASE_EXPIRED")
        elif self.recovery is not None and now - self.recovery["updated"] >= .25:
            self._event("RECOVERY_FAILED", {"rid": self.recovery["rid"], "st": "FAULT_STOP", "why": "VISION_TIMEOUT"})
            self._fail("VISION_TIMEOUT")
        elif self.recovery is not None and now - self.recovery["started"] >= 15:
            self._event("RECOVERY_FAILED", {"rid": self.recovery["rid"], "st": "RECOVERY_FAILED", "why": "TOTAL_TIMEOUT"})
            self._fail("TOTAL_TIMEOUT")
        for wheel, target in enumerate(self.targets):
            self._fractions[wheel] += abs(target) * (now - self._last_update) / 10.21
            increment = int(self._fractions[wheel])
            self.encoder_counts[wheel] += increment
            self._fractions[wheel] -= increment
        self._last_update = now
        if self.periodic_telemetry and self.session and now - self._last_telemetry >= .2:
            self._last_telemetry = now
            self._telemetry(now)

    def send(self, data):
        self.tick()
        if not self.connected:
            raise OSError("Mock is closed")
        frame = decode(data)
        self.commands.append(frame)
        if frame.kind != "CMD" or frame.id == 0:
            return
        if frame.session != self.session:
            if frame.name != "HELLO" or frame.payload or self.armed:
                self._reply(frame, "SESSION")
                return
            self.session = frame.session
            self.token += 1
            self.highest = 0
            self.responses.clear()
        if frame.id in self.responses:
            original, error, done = self.responses[frame.id]
            self._reply(frame, "ID_CONFLICT" if original != frame else error, done)
            return
        if frame.id <= self.highest:
            self._reply(frame, "STALE")
            return
        self.highest = frame.id
        error, done = self._dispatch(frame)
        self.responses[frame.id] = (frame, error, done)
        if len(self.responses) > 8:
            self.responses.popitem(last=False)
        self._reply(frame, error, done)

    def _reply(self, frame, error=None, done=None):
        if not self.drop_replies:
            fields = {"command_id": str(frame.id)}
            if error:
                self.inbox.append(encode(replace(frame, kind="ERR", payload={**fields, "code": error})))
            else:
                self.inbox.append(encode(replace(frame, kind="ACK", payload=fields)))
                self.inbox.append(encode(replace(frame, kind="DONE", payload={**fields, **(done or {})})))

    def _dispatch(self, frame):
        name, p = frame.name, frame.payload
        now = self.clock()
        if name == "HELLO" and not p:
            return None, {"boot_id": self._boot_id(), "arm_token": str(self.token), "profile": "PHASE5",
                          "bench": str(int(self.bench)), "cal": str(int(self.calibrated)),
                          **({"ol": (MISSION_PWM_PROFILE if self.mission_field else EXPERIMENTAL_PWM_PROFILE if self.experimental_field else FIELD_PWM_PROFILE) if self.pwm_field else LIFTED_PWM_PROFILE,
                              "pwm_max": str(self.pwm_limit)}
                             if self.pwm_capable else {}),
                          **({"field": "1"} if self.pwm_field else {}),
                          **({"manual_pwm": "1"} if self.manual_pwm else {}),
                          **({"turn_rev": "240"} if self.turn else {})}
        if name in ("STOP", "DISARM", "E_STOP") and not p:
            self._fail("E_STOP") if name == "E_STOP" else self._stop()
        elif name == "CLEAR_FAULT" and not p:
            if self.armed:
                return "BUSY", None
            self.fault = None
        elif name == "STATUS_REQUEST" and not p:
            if self.status_telemetry:
                self._telemetry(now)
        elif name in ("ARM", "ARM_PWM"):
            pwm = name == "ARM_PWM"
            confirmation = "FIELD" if pwm and self.pwm_field else "LIFTED"
            if p != {"confirm": confirmation, "boot_id": self._boot_id(), "arm_token": str(self.token)}:
                return "INVALID", None
            allowed = self.pwm_capable if pwm else self.bench
            if not allowed or self.fault or self.armed:
                return ("SAFE_MODE" if not allowed else "FAULT" if self.fault else "INTERLOCK"), None
            if not pwm and not self.calibrated:
                return "CALIBRATION_PENDING", None
            self.armed, self.heartbeat_until = True, now + .35
            self.armed_at = now
            self.pwm_armed = pwm
            if pwm and self.pwm_field:
                self.field_until = None if self.mission_field else now + (60.0 if self.experimental_field else 10.0)
            self._event("ARM_STATUS", {"armed": 1})
        elif name == "HEARTBEAT" and set(p) == {"motion_permit"} and p["motion_permit"] in ("0", "1"):
            if p["motion_permit"] == "0":
                self._stop()
            elif not self.armed:
                return "NOT_ARMED", None
            else:
                self.heartbeat_until = now + .35
        elif name == "SET_WHEEL_SPEED" and set(p) == {"left_mm_s", "right_mm_s", "lease_ms", "valid"}:
            if p["valid"] != "1":
                return "INVALID", None
            try:
                left, right, lease = (int(p[k]) for k in ("left_mm_s", "right_mm_s", "lease_ms"))
            except ValueError:
                return "INVALID", None
            if not 0 < lease <= 300 or max(abs(left), abs(right)) > 120:
                return "INVALID", None
            if not self.armed:
                return "NOT_ARMED", None
            if self.pwm_armed:
                return "WRONG_MODE", None
            if min(left, right) < 0:
                return "DRIVE_REJECTED", None
            self.targets, self.lease_until = (left, right), now + lease / 1000
        elif name == "RECOVERY_REQUEST" and set(p) == {"rid", "dir", "frame", "age"}:
            if not self.armed or not self.pwm_field or self.recovery is not None or self.pwm_owner == "manual":
                return "RECOVERY_REJECTED", None
            self.recovery = {"rid": p["rid"], "frame": int(p["frame"]), "started": now, "updated": now, "valid": 0}
            self.pwm, self.lease_until = (0, 0), 0
            self._event("RECOVERY_STATUS", {"rid": p["rid"], "st": "DEGRADED_CONFIRM", "why": "NONE"})
        elif name == "RECOVERY_VISION_UPDATE" and set(p) == {"rid", "frame", "age", "vis", "steer"}:
            if self.recovery is None or self.recovery["rid"] != p["rid"] or int(p["frame"]) <= self.recovery["frame"]:
                return "RECOVERY_REJECTED", None
            self.recovery.update(frame=int(p["frame"]), updated=now)
            self.recovery["valid"] = self.recovery["valid"] + 1 if p["vis"] == "2" else 0
            if p["vis"] == "3":
                self._event("RECOVERY_FAILED", {"rid": p["rid"], "st": "FAULT_STOP", "why": "MARKER"})
                self._fail("MARKER")
            elif self.recovery["valid"] >= 5:
                self._event("RECOVERY_COMPLETE", {"rid": p["rid"], "st": "RECOVERY_COMPLETE", "why": "SUCCESS"})
                if self.field_until is not None:
                    self.field_until += now - self.recovery["started"]
                self.recovery = None
        elif name == "RECOVERY_CANCEL" and set(p) == {"rid"}:
            if self.recovery is None or self.recovery["rid"] != p["rid"]:
                return "RECOVERY_REJECTED", None
            self._event("RECOVERY_FAILED", {"rid": p["rid"], "st": "FAULT_STOP", "why": "CANCELLED"})
            self._stop()
        elif name == "SET_WHEEL_PWM" and set(p) == {"left_pwm", "right_pwm", "lease_ms"}:
            try:
                left, right, lease = (int(p[k]) for k in ("left_pwm", "right_pwm", "lease_ms"))
            except ValueError:
                return "INVALID", None
            low, high = min(left, right), max(left, right)
            pivot = low < 0
            if (not 0 < lease <= 300 or high > self.pwm_limit or
                    (pivot and (not self.pwm_field or low != -FIELD_PIVOT_REVERSE_PWM
                                or not 180 <= high <= FIELD_PIVOT_FORWARD_PWM or lease > 100))):
                return "INVALID", None
            if not self.armed:
                return "NOT_ARMED", None
            if not self.pwm_armed:
                return "WRONG_MODE", None
            if self.pwm_owner == "manual":
                return "WRONG_MODE", None
            if self.recovery is not None:
                return "RECOVERY_OWNS_DRIVE", None
            if pivot:
                side = -1 if left < 0 else 1
                if self.pivot_finished or (self.pivot_side is not None and side != self.pivot_side):
                    return "DRIVE_REJECTED", None
                if self.pivot_until is None:
                    self.pivot_until = now + FIELD_PIVOT_WINDOW_S
                    self.pivot_side = side
                if now + lease / 1000 > self.pivot_until + 1e-9:
                    return "DRIVE_REJECTED", None
            elif self.pivot_until is not None:
                self.pivot_finished = True
            if not left and not right:
                self._stop()
            else:
                self.pwm_owner = "autonomous"
                self.pwm, self.lease_until = (left, right), now + lease / 1000
        elif name == "SET_MANUAL_PWM" and set(p) == {"left_pwm", "right_pwm", "lease_ms"}:
            try:
                left, right, lease = (int(p[k]) for k in ("left_pwm", "right_pwm", "lease_ms"))
            except ValueError:
                return "INVALID", None
            low, high = min(left, right), max(left, right)
            turning = self.turn and low < 0 < high
            if (not self.manual_pwm or low < (-240 if turning else -180) or high > self.pwm_limit
                    or not 0 < lease <= (300 if turning else 200)):
                return "INVALID", None
            if not self.armed:
                return "NOT_ARMED", None
            if not self.pwm_armed:
                return "WRONG_MODE", None
            if self.recovery is not None:
                return "RECOVERY_OWNS_DRIVE", None
            if self.pwm_owner == "autonomous":
                return "WRONG_MODE", None
            if self.pwm_owner is None:
                if self.mission_field:
                    self.field_until = self.armed_at+120.0
                else:
                    self.field_until += 60.0 if self.experimental_field else 110.0
                self.pwm_owner = "manual"
            if low < -180 or lease > 200:
                self.turn_until = self.turn_until or now + 15
                if now + lease / 1000 > self.turn_until:
                    return "DRIVE_REJECTED", None
            self.pwm, self.lease_until = (left, right), now + lease / 1000 if left or right else 0
        else:
            return "INVALID", None
        return None, None

    def receive(self, timeout_ms):
        self.tick()
        result = b"".join(self.inbox)
        self.inbox.clear()
        return result
