"""Pi orchestration for the isolated PTZ_SIM v1 profile."""
import asyncio
from dataclasses import dataclass
import json
from typing import Protocol

from pbl6_edge.communication.frame import Frame, decode, encode


class PTZError(RuntimeError):
    pass


def validate(pan, tilt, z):
    for value, maximum in zip((pan, tilt, z), (180, 180, 150)):
        if type(value) is not int or not 0 <= value <= maximum:
            raise ValueError("Invalid simulation target")


@dataclass(frozen=True)
class Preset:
    pan_angle: int
    tilt_angle: int
    z_position_mm: int
    settling_time_ms: int
    capture_enabled: bool

    @property
    def target(self):
        return self.pan_angle, self.tilt_angle, self.z_position_mm

    def __post_init__(self):
        validate(*self.target)
        if type(self.settling_time_ms) is not int or not 0 <= self.settling_time_ms <= 60000:
            raise ValueError("Invalid settling time")
        if type(self.capture_enabled) is not bool:
            raise ValueError("Invalid capture flag")


class PTZPresetManager:
    def __init__(self, path):
        with open(path, encoding="utf-8") as stream:
            data = json.load(stream)
        if data["version"] != 1 or data["source"] != "SIM":
            raise ValueError("Expected simulation presets v1")
        self.presets = {name: Preset(**values) for name, values in data["presets"].items()}
        if not {"HOME", "FRONT", "LEFT", "CENTER", "RIGHT", "HIGH"} <= self.presets.keys():
            raise ValueError("Missing preset")


class SimulationLink(Protocol):
    session: str

    async def exchange(self, now_ms: int, frame: bytes) -> list[bytes]: ...


class PTZStateTracker:
    def __init__(self):
        self.state = "BOOT"
        self.position = None
        self.limits = None
        self.confirmed_id = None
        self.reached_at = None
        self.error = None

    def update(self, frame):
        p = frame.payload
        if p["source"] != "SIM":
            raise PTZError("SOURCE")
        position = tuple(int(p[key]) for key in ("pan", "tilt", "z"))
        validate(*position)
        self.position = position
        self.state = p["state"]
        self.limits = p["min"] == "1", p["max"] == "1"
        self.error = p["error"]
        if self.state != "POSITION_REACHED":
            self.confirmed_id = None
            self.reached_at = None


class PTZSerialClient:
    """A bounded virtual-time exchange. Never opens a USB device."""
    def __init__(self, link: SimulationLink):
        self.link = link
        self.tracker = PTZStateTracker()
        self.now = 0
        self.sequence = 0
        self.lock = asyncio.Lock()
        self.lost = False

    async def send(self, name, target=None, *, elapsed=0):
        async with self.lock:
            if self.lost:
                raise PTZError("LINK_LOST")
            if type(elapsed) is not int or elapsed < 0:
                raise ValueError("Invalid virtual time")
            self.sequence += 1
            self.now += elapsed
            fields = {"seq": str(self.sequence), "ts": str(self.now)}
            if target is not None:
                validate(*target)
                fields.update(zip(("pan", "tilt", "z"), map(str, target)))
            cmd = Frame(self.link.session, self.sequence, "CMD", name, fields)
            raw = encode(cmd)
            try:
                batch = await asyncio.wait_for(self.link.exchange(self.now, raw), 0.3)
                replies = [decode(line) for line in batch]
                if any(r.session != cmd.session for r in replies):
                    raise PTZError("SESSION")
                own = [r for r in replies if r.id == cmd.id and r.name == name]
                for reply in replies:
                    self.tracker.update(reply)
                if len(own) == 1 and own[0].kind == "ERR" and own[0].payload["accepted"] == "0":
                    return cmd.id, replies
                expected = ["ACK"] if name in ("PTZ_HOME", "PTZ_MOVE", "PTZ_PRESET") else ["ACK", "DONE"]
                if [r.kind for r in own] != expected or any(r.payload["accepted"] != "1" for r in own):
                    raise PTZError("ACK_TIMEOUT")
                return cmd.id, replies
            except (asyncio.CancelledError, asyncio.TimeoutError, OSError, ValueError, KeyError, PTZError) as exc:
                self.lost = True
                self.tracker.state = "FAULT"
                self.tracker.confirmed_id = None
                self.tracker.error = "LINK_LOST"
                if isinstance(exc, asyncio.CancelledError):
                    raise
                raise PTZError("LINK_LOST") from exc


class PTZManager:
    def __init__(self, client, presets):
        self.client = client
        self.tracker = client.tracker
        self.presets = presets.presets
        self.busy = False
        self._completion = []

    async def control(self, name, elapsed=0):
        if name not in ("PTZ_STATUS", "PTZ_STOP", "PTZ_ESTOP", "PTZ_CLEAR_FAULT"):
            raise PTZError("INVALID_CONTROL")
        command_id, replies = await self.client.send(name, elapsed=elapsed)
        for reply in replies:
            # An independent STATUS or priority stop can drain a motion's result.
            if self.busy and reply.id != command_id:
                self._completion.append(reply)
            if reply.id == command_id and reply.kind == "ERR":
                raise PTZError(reply.payload["error"])
        return replies

    async def _motion(self, name, target=None):
        if self.busy:
            raise PTZError("BUSY")
        self.busy = True
        self._completion.clear()
        try:
            command_id, replies = await self.client.send(name, target)
            deadline = self.client.now + 2200
            reached = False
            while True:
                for reply in replies:
                    if reply.id != command_id:
                        continue
                    if reply.kind == "EVENT" and reply.name == "POSITION_REACHED":
                        reached = True
                    if reply.name != name:
                        continue
                    if reply.kind == "ERR":
                        raise PTZError(reply.payload["error"])
                    if reply.kind == "DONE":
                        if reply.payload["accepted"] != "1" or reply.payload["error"] != "NONE":
                            raise PTZError("UNCONFIRMED")
                        if name == "PTZ_HOME" and self.tracker.state == "READY":
                            return command_id
                        if (reached and self.tracker.state == "POSITION_REACHED"
                                and self.tracker.position == target):
                            self.tracker.confirmed_id = command_id
                            self.tracker.reached_at = self.client.now
                            return command_id
                        raise PTZError("UNCONFIRMED")
                if self.tracker.state in ("FAULT", "ESTOP", "UNHOMED"):
                    raise PTZError("INTERRUPTED" if self.tracker.error == "NONE" else self.tracker.error)
                if self.client.now >= deadline:
                    await self.control("PTZ_STOP")
                    raise PTZError("DONE_TIMEOUT")
                await self.control("PTZ_STATUS", 20)
                replies, self._completion = self._completion, []
        finally:
            self.busy = False

    async def home(self):
        return await self._motion("PTZ_HOME")

    async def move(self, pan, tilt, z):
        return await self._motion("PTZ_MOVE", (pan, tilt, z))

    async def preset(self, name):
        return await self._motion("PTZ_PRESET", self.presets[name].target)
