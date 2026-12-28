"""Inspect plants with the separate USB webcam after PTZ position confirmation."""
import json
import time
from threading import Lock
from pathlib import Path

from pbl6_edge.camera.frames import CameraError
from pbl6_edge.camera.usb_webcam import UsbWebcam


def load_station_presets(path):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    if data.get('version') != 2 or data.get('z_max_mm') != 150 or data.get('park') != [90,0]:
        raise ValueError('Invalid station PTZ configuration')
    presets = data['presets']
    if list(presets) != ['FRONT','LEFT','CENTER','RIGHT','HIGH']:
        raise ValueError('Invalid station preset sequence')
    for target in presets.values():
        pan, z = target
        if type(pan) is not int or type(z) is not int or not 0 <= pan <= 180 or not 0 <= z <= 150:
            raise ValueError('Invalid Pan or Z preset')
    return [(name,tuple(target)) for name,target in presets.items()]


class StationCapture:
    def __init__(self, device, output, on_capture=None, settle_s=0., retry_s=0.):
        self.device, self.output = device, Path(output)
        self._camera_lock = Lock()
        self.on_capture = on_capture
        self.settle_s = settle_s
        self.retry_s = retry_s

    def capture_frame(self, settle_s=0.):
        """Capture under a shared lock, streaming first so exposure and focus settle."""
        with self._camera_lock:
            with UsbWebcam((640,480),device=self.device,target_fps=15) as camera:
                ready_at = time.monotonic()+settle_s
                frame = camera.capture()
                while time.monotonic() < ready_at:
                    frame = camera.capture()
                return frame

    def capture_jpeg(self):
        """Return a bounded JPEG for the app without opening another camera handle."""
        import cv2
        frame = self.capture_frame()
        ok, encoded = cv2.imencode('.jpg', frame.bgr, [cv2.IMWRITE_JPEG_QUALITY, 78])
        if not ok or len(encoded) > 300_000:
            raise OSError('Inspection camera JPEG is unavailable or too large')
        return encoded.tobytes()

    def __call__(self, station, session, preset, position):
        import cv2
        folder = self.output / station / session
        folder.mkdir(parents=True, exist_ok=True)
        # A lock serializes station photos with app live preview. Each access
        # opens the same camera exclusively; no second client owns the device.
        retry_until = time.monotonic()+self.retry_s
        while True:
            try:
                frame = self.capture_frame(self.settle_s)
                break
            except CameraError:
                # A USB camera that lost power needs seconds to appear again.
                if time.monotonic() >= retry_until:
                    raise
                time.sleep(.5)
        path = folder / (preset+'.png')
        if not cv2.imwrite(str(path),frame.bgr):
            raise OSError('Failed to save station image')
        captured_at = time.time()
        metadata = dict(
            station=station,session=session,preset=preset,source='USB',
            verified_physical=False,device=self.device,command_id=position['command_id'],
            pan_estimated=position['pan_estimated'],
            z_estimated_mm=position['z_estimated_mm'],capture_ms=frame.capture_ms,
            captured_at_unix=captured_at,camera_metadata=frame.metadata)
        path.with_suffix('.json').write_text(json.dumps(metadata,indent=2),encoding='utf-8')
        if self.on_capture:
            path = self.on_capture(dict(**metadata,path=path)) or path
        return path
