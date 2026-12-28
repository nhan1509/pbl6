"""PTZ JSONL v1.1 codec for the optional S3 profile. No serial port ownership."""
import json
import math
import re
from collections import deque
from threading import Lock

FIELDS = {
    "PTZ_HOME": (), "PTZ_PAN": ("pan",), "PTZ_TILT": ("tilt",), "PTZ_Z": ("z_mm",),
    "PTZ_PRESET": ("pan", "tilt", "z_mm"), "PTZ_STATUS": (), "PTZ_STOP": (),
    "PTZ_ESTOP": (), "PTZ_CLEAR_FAULT": (),
    "PTZ_PAIR": ("pan", "tilt"), "PTZ_STEPS": ("steps",), "PTZ_CYCLE": ("steps",),
    "PTZ_ARM_UNLOADED": (), "PTZ_HOLD": (),
}


def encode(command_id, sequence, name, payload):
    if not re.fullmatch(r"PTZ_[0-9]{1,10}", command_id) or not 0 < int(command_id[4:]) <= 0xffffffff:
        raise ValueError("Invalid PTZ id")
    if type(sequence) is not int or not 0 < sequence <= 0xffffffff:
        raise ValueError("Invalid PTZ sequence")
    if name not in FIELDS or not isinstance(payload, dict):
        raise ValueError("Invalid command")
    if set(payload) != set(FIELDS[name]) and not (name == "PTZ_Z" and set(payload) == {"delta_mm"}):
        raise ValueError("Invalid PTZ fields")
    if "steps" in payload and (type(payload["steps"]) is not int or abs(payload["steps"]) > 0x7fffffff):
        raise ValueError("Invalid step count")
    for value in payload.values():
        if (type(value) not in (float, int) or abs(value) > 0xffffffff
                or not math.isfinite(value) or round(value, 3) != value):
            raise ValueError("Invalid PTZ number")
    body = dict(command_id=command_id, sequence=sequence, type=name, payload=payload)
    raw = json.dumps(body, separators=(",", ":")).encode("ascii")
    if len(raw) > 256:
        raise ValueError("PTZ line too long")
    return raw + b"\n"


def decode(raw):
    if len(raw) > 640 or not raw.endswith(b"\n"):
        raise ValueError("Invalid PTZ frame")
    data = json.loads(raw.decode("ascii"))
    if (not isinstance(data, dict) or data.get("v") != 1 or data.get("verified_physical") is not False
            or data.get("status") not in ("ACCEPTED", "REJECTED", "EXECUTED", "FAILED")
            or not isinstance(data.get("command_id"), str) or "ptz_state" not in data or "error" not in data):
        raise ValueError("Invalid PTZ telemetry")
    return data


class PTZChannel:
    """Single outgoing slot, no retries. Application supplies monotonic seconds."""
    def __init__(self):
        self._lock = Lock()
        self._responses = deque(maxlen=32)
        self.reset()

    def reset(self):
        with self._lock:
            self._slot = None
            self._responses.clear()
            self._json = None
            self._start = True

    def submit(self, command_id, sequence, name, payload, now):
        line = encode(command_id, sequence, name, payload)
        with self._lock:
            if self._slot and (name not in ("PTZ_STOP", "PTZ_ESTOP") or self._slot[0] == "PTZ_ESTOP"):
                return False
            self._slot = (name, now, line)
            return True

    def take(self, now, *, priority_only=False, allow_motion=True):
        with self._lock:
            if not self._slot:
                return None
            name, created, raw = self._slot
            urgent = name in ("PTZ_STOP", "PTZ_ESTOP")
            if priority_only and not urgent:
                return None
            self._slot = None
            if not allow_motion and not urgent and name != "PTZ_STATUS":
                return None
            if not urgent and not 0 <= now - created < 0.3:
                return None
            return raw

    def poll(self):
        with self._lock:
            return self._responses.popleft() if self._responses else None

    def vehicle(self, byte):
        if self._start and byte == ord("{"):
            self._json = bytearray()
        self._start = byte == 10
        if self._json is None:
            return True
        if len(self._json) <= 640:
            self._json.append(byte)
        if self._start:
            line, self._json = self._json, None
            try:
                response = decode(line)
            except (ValueError, RecursionError):
                return False
            with self._lock:
                self._responses.append(response)
        return False
