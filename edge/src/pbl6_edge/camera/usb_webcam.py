"""USB UVC capture using V4L2, with explicit device selection and retry."""
from pathlib import Path
import re
import subprocess
from time import monotonic, monotonic_ns

from .frames import CameraError, CameraFrame


def discover_usb():
    stable = sorted(Path('/dev/v4l/by-id').glob('*video-index0'))
    if stable:
        return [str(path) for path in stable]
    devices = []
    for entry in sorted(Path('/sys/class/video4linux').glob('video*')):
        if (entry / 'index').is_file() and (entry / 'index').read_text().strip() != '0':
            continue
        if any((parent / 'idVendor').is_file() for parent in entry.resolve().parents):
            devices.append('/dev/' + entry.name)
    return devices


class UsbWebcam:
    def __init__(self, size, *, device=None, target_fps=30, pixel_format='MJPG', controls=None,
                 rotate_clockwise=False):
        self.size = tuple(size)
        self.rotate_clockwise = rotate_clockwise
        self.device = device
        self.target_fps = target_fps
        self.pixel_format = pixel_format
        self.controls = controls or {}
        self.model = 'USB webcam'
        self.lens_position = None
        self.actual_fps = None
        self.actual_format = None
        self.active_device = None
        self._capture = None
        self._retry_at = 0.0

    def __enter__(self):
        self._open()
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        if self._capture is not None:
            self._capture.release()
            self._capture = None

    def _apply_controls(self, device):
        if not self.controls:
            return
        try:
            result = subprocess.run(['v4l2-ctl', '-d', device, '--list-ctrls'], check=True,
                                    capture_output=True, text=True, timeout=3)
            supported = set(re.findall(r'^\s*(\w+)\s+0x', result.stdout, re.MULTILINE))
            for name, value in self.controls.items():
                if name not in supported or type(value) is not int:
                    raise CameraError(f'Unsupported webcam control: {name}')
                subprocess.run(['v4l2-ctl', '-d', device, '--set-ctrl', f'{name}={value}'],
                               check=True, capture_output=True, timeout=3)
        except (OSError, subprocess.SubprocessError) as exc:
            raise CameraError(f'Webcam control configuration failed: {exc}') from exc

    def _open(self):
        import cv2
        candidates = [self.device] if self.device else discover_usb()
        if not candidates:
            raise CameraError('No USB webcam found; inspect /dev/v4l/by-id and v4l2-ctl --list-devices')
        if self.device is None and len(candidates) > 1:
            raise CameraError('Multiple webcam endpoints; specify --camera-device with a stable by-id path')
        device = candidates[0]
        cap = cv2.VideoCapture(device, cv2.CAP_V4L2)
        try:
            if not cap.isOpened():
                raise CameraError(f'Cannot open {device}')
            for prop, value in ((cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*self.pixel_format)),
                                (cv2.CAP_PROP_FRAME_WIDTH, self.size[0]),
                                (cv2.CAP_PROP_FRAME_HEIGHT, self.size[1]),
                                (cv2.CAP_PROP_FPS, self.target_fps)):
                cap.set(prop, value)
            self._apply_controls(device)
            ok, frame = cap.read()
            if not ok or frame is None or frame.shape[:2] != self.size[::-1]:
                raise CameraError(f'Webcam does not provide requested {self.size} frames')
            self.actual_fps = cap.get(cv2.CAP_PROP_FPS)
            fourcc = int(cap.get(cv2.CAP_PROP_FOURCC))
            self.actual_format = ''.join(chr((fourcc >> (8*i)) & 255) for i in range(4))
            self.active_device = device
            self.model = Path(device).name
            self._capture = cap
        except BaseException:
            cap.release()
            raise

    def capture(self):
        import cv2
        if self._capture is None:
            if monotonic() < self._retry_at:
                raise CameraError('USB webcam reconnect pending')
            self._retry_at = monotonic() + 1.0
            self._open()
        start = monotonic()
        try:
            ok, frame = self._capture.read()
        except cv2.error:
            ok, frame = False, None
        if not ok or frame is None or frame.shape[:2] != self.size[::-1]:
            self.close()
            self._retry_at = monotonic() + 1.0
            raise CameraError('USB webcam frame unavailable')
        if self.rotate_clockwise:
            frame = cv2.rotate(frame, cv2.ROTATE_90_CLOCKWISE)
        return CameraFrame(frame, {'ReceivedMonotonicNs': monotonic_ns(), 'device': self.active_device,
                                  'negotiated_fps': self.actual_fps, 'pixel_format': self.actual_format},
                           (monotonic() - start) * 1000)
