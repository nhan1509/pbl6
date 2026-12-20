"""Capture using an injected camera or an existing acquisition worker's frame provider."""
import asyncio
import json
from pathlib import Path
from uuid import uuid4

from .manager import PTZError


class CaptureManager:
    def __init__(self, camera, directory, stopped):
        self.camera = camera
        self.directory = Path(directory)
        self.stopped = stopped

    def require_stopped(self):
        if self.stopped() is not True:
            raise PTZError("ROBOT_NOT_STOPPED")

    def check(self, ptz, preset, command_id):
        self.require_stopped()
        tracker = ptz.tracker
        if (not preset.capture_enabled or tracker.state != "POSITION_REACHED"
                or command_id is None or tracker.confirmed_id != command_id
                or tracker.position != preset.target or tracker.reached_at is None
                or ptz.client.now - tracker.reached_at < preset.settling_time_ms
                or ptz.busy or ptz.client.lost):
            raise PTZError("CAPTURE_INHIBITED")

    def save(self, frame, metadata):
        self.directory.mkdir(parents=True, exist_ok=True)
        stem = self.directory / f"{metadata['session']}-{metadata['index']:03d}"
        if isinstance(frame, bytes):
            if not frame:
                raise PTZError("EMPTY_FRAME")
            image = stem.with_suffix(".ppm")
            image.write_bytes(frame)
        else:
            # Picamera2Manager.CameraFrame already holds a numpy BGR array.
            import numpy as np
            image = stem.with_suffix(".npy")
            np.save(image, frame.bgr, allow_pickle=False)
            metadata["capture_ms"] = frame.capture_ms
        metadata["image"] = image.name
        stem.with_suffix(".json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        return image

    async def capture(self, ptz, station, session, index, name, command_id):
        preset = ptz.presets[name]
        self.check(ptz, preset, command_id)
        frame = await asyncio.to_thread(self.camera.capture)
        self.check(ptz, preset, command_id)
        metadata = dict(station=station, session=session, index=index, preset=name,
                        command_id=command_id, source="SIM", verified_physical=False,
                        pan_angle=preset.pan_angle, tilt_angle=preset.tilt_angle,
                        z_position_mm=preset.z_position_mm, reached_ms=ptz.tracker.reached_at,
                        capture_at_ms=ptz.client.now, settling_time_ms=preset.settling_time_ms)
        return await asyncio.to_thread(self.save, frame, metadata)


class CaptureSessionManager:
    def __init__(self, ptz, capture):
        self.ptz = ptz
        self.capture = capture
        self.status = "IDLE"
        self.images = []

    async def run(self, station, names):
        if self.status == "RUNNING":
            raise PTZError("SESSION_BUSY")
        self.status = "RUNNING"
        self.images = []
        session = uuid4().hex
        try:
            if not isinstance(station, str) or not station.strip() or not names:
                raise PTZError("INVALID_SESSION")
            self.capture.require_stopped()
            for index, name in enumerate(names):
                preset = self.ptz.presets[name]
                if not preset.capture_enabled:
                    raise PTZError("CAPTURE_DISABLED")
                self.capture.require_stopped()
                command_id = await self.ptz.preset(name)
                remaining = preset.settling_time_ms
                while remaining:
                    self.capture.require_stopped()
                    step = min(remaining, 100)
                    await self.ptz.control("PTZ_STATUS", step)
                    if self.ptz.tracker.confirmed_id != command_id:
                        raise PTZError("POSITION_LOST")
                    remaining -= step
                image = await self.capture.capture(self.ptz, station, session, index,
                                                   name, command_id)
                self.images.append(image)
            self.status = "COMPLETED"
            return list(self.images)
        finally:
            if self.status == "RUNNING":
                self.status = "FAILED"
