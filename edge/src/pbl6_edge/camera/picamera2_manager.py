"""Capture CSI frames for camera validation on Raspberry Pi."""

import logging
from math import isfinite
from time import perf_counter
from typing import Optional
from .frames import CameraError, CameraFrame

LOG = logging.getLogger(__name__)
RESOLUTIONS = {"640x480": (640, 480), "320x240": (320, 240)}
TARGET_FPS = 30
SENSOR_MODEL = "imx708"


def _picamera2_class():
    try:
        from picamera2 import Picamera2
    except ImportError as error:
        raise CameraError("Picamera2/libcamera unavailable. Run the Pi installation script.") from error
    return Picamera2


class Picamera2Manager:
    def __init__(self, size: tuple[int, int], lens_position: Optional[float] = None,
                 *, target_fps: float = TARGET_FPS):
        if size not in RESOLUTIONS.values():
            raise ValueError("Unsupported resolution")
        if lens_position is not None and (not isfinite(lens_position) or lens_position < 0):
            raise ValueError("LensPosition must be a finite, non-negative value in dioptres")
        if not isfinite(target_fps) or not 1 <= target_fps <= TARGET_FPS:
            raise ValueError(f"Camera target FPS must be in 1..{TARGET_FPS}")
        self.size = size
        self.target_fps = target_fps
        self._manual_lens_position = lens_position
        self.lens_position = lens_position
        self.model = SENSOR_MODEL
        self._camera = None

    @staticmethod
    def list_cameras() -> list[dict]:
        return _picamera2_class().global_camera_info()

    def __enter__(self):
        if self._camera is not None:
            raise CameraError("Camera is already open")
        camera_class = _picamera2_class()
        try:
            from libcamera import controls

            matches = [
                item for item in camera_class.global_camera_info()
                if SENSOR_MODEL in item.get("Model", "").lower()
            ]
            if len(matches) != 1:
                raise CameraError(f"Expected one IMX708 CSI camera, found {len(matches)}")
            self.model = matches[0]["Model"]
            self._camera = camera_class(matches[0]["Num"])
            camera = self._camera
            available = camera.camera_controls
            if not {"AfMode", "LensPosition", "FrameDurationLimits"} <= available.keys():
                raise CameraError("Camera lacks required focus or frame-duration controls")
            frame_us = round(1_000_000 / self.target_fps)
            settings = {"FrameDurationLimits": (frame_us, frame_us)}
            self.lens_position = self._manual_lens_position
            if self.lens_position is not None:
                minimum, maximum, _ = available["LensPosition"]
                if not minimum <= self.lens_position <= maximum:
                    raise CameraError(f"LensPosition outside camera range [{minimum}, {maximum}] D")
                settings.update(AfMode=controls.AfModeEnum.Manual, LensPosition=self.lens_position)

            # Picamera2 RGB888 exposes BGR byte order to OpenCV.
            config = camera.create_video_configuration(
                main={"size": self.size, "format": "RGB888"},
                controls=settings, queue=False, display=None,
            )
            camera.configure(config)
            if tuple(camera.camera_configuration()["main"]["size"]) != self.size:
                raise CameraError("Negotiated resolution differs from the requested size")
            camera.start()
            if self.lens_position is None:
                try:
                    focused = camera.wait(camera.autofocus_cycle(wait=False), timeout=10)
                except TimeoutError as error:
                    raise CameraError("Autofocus timed out after 10 seconds") from error
                if not focused:
                    raise CameraError("Autofocus failed. Use a high-contrast target or set --lens-position.")
                self.lens_position = self.capture().metadata.get("LensPosition")
                if self.lens_position is None:
                    raise CameraError("Autofocus completed without LensPosition metadata")
                camera.set_controls({
                    "AfMode": controls.AfModeEnum.Manual,
                    "LensPosition": self.lens_position,
                })
            return self
        except BaseException as error:
            self._close_after_error()
            if isinstance(error, Exception) and not isinstance(error, CameraError):
                raise CameraError(f"Camera initialization failed: {error}") from error
            raise

    def capture(self) -> CameraFrame:
        camera = self._camera
        if camera is None:
            raise CameraError("Camera is not open")
        started = perf_counter()
        try:
            request = camera.wait(camera.capture_request(wait=False), timeout=5)
            try:
                image = request.make_array("main")
                metadata = request.get_metadata()
            finally:
                request.release()
        except Exception as error:
            reason = str(error) or type(error).__name__
            raise CameraError(f"Frame capture failed: {reason}") from error
        return CameraFrame(image, metadata, (perf_counter() - started) * 1000)

    def __exit__(self, error_type, error, traceback):
        if error_type is None:
            self.close()
        else:
            self._close_after_error()

    def _close_after_error(self):
        try:
            self.close()
        except CameraError as error:
            LOG.warning("event=camera_close_failed reason=%s", error)

    def close(self):
        camera, self._camera = self._camera, None
        if camera is not None:
            try:
                camera.close()
            except Exception as error:
                raise CameraError(f"Camera close failed: {error}") from error
