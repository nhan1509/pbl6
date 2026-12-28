"""Live pictures of the plant camera while the operator inspects a station."""
from threading import Event, Lock, Thread
from time import monotonic

from pbl6_edge.camera.frames import CameraError


class PlantLiveView:
    """Keep the inspection camera open only between start() and stop().

    `capture` is StationCapture: its lock keeps one owner of the camera at a time.
    """
    def __init__(self, capture, emit, *, open_camera=None, max_age_s=2., fps=8.):
        self.capture, self.emit = capture, emit
        self.open_camera = open_camera or self._open
        self.max_age_s, self.period = max_age_s, 1./fps
        self.lock, self.stopping, self.thread = Lock(), Event(), None
        self.jpeg = self.at = None

    def _open(self):
        from pbl6_edge.camera.usb_webcam import UsbWebcam
        return UsbWebcam((640,480),device=self.capture.device,target_fps=15)

    @property
    def active(self):
        return self.thread is not None

    def start(self):
        if self.thread is None:
            self.stopping = Event()
            self.thread = Thread(target=self._run,args=(self.stopping,),name='plant-live',daemon=True)
            self.thread.start()

    def stop(self):
        """Ask the worker to release the camera; the control loop never waits for it."""
        self.stopping.set()
        self.thread = None
        with self.lock:
            self.jpeg = self.at = None

    def _run(self, stopping):
        import cv2
        failed = False
        while not stopping.is_set():
            try:
                with self.capture._camera_lock, self.open_camera() as camera:
                    encoded_at = 0.
                    while not stopping.is_set():
                        frame = camera.capture()
                        if monotonic()-encoded_at < self.period:
                            continue
                        encoded_at = monotonic()
                        ok, data = cv2.imencode('.jpg',frame.bgr,[cv2.IMWRITE_JPEG_QUALITY,75])
                        with self.lock:
                            if ok and not stopping.is_set():
                                self.jpeg, self.at = data.tobytes(), monotonic()
                        failed = False
            except (CameraError,OSError) as error:
                if not failed:
                    self.emit(dict(event='plant_live_failed',reason=str(error)))
                failed = True
                stopping.wait(1.)

    def latest(self):
        with self.lock:
            if self.jpeg is None or monotonic()-self.at > self.max_age_s:
                return None
            return self.jpeg
