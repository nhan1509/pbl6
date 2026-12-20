"""Keep experimental encoder control responsive when a webcam read stalls."""
from queue import Empty, Queue
from threading import Event, Thread

from .frames import CameraError


class ExperimentalCameraReader:
    def __init__(self, camera):
        self.camera = camera
        self.latest = Queue(maxsize=1)
        self.closed = Event()
        self.worker = Thread(target=self._read, name='experimental-camera', daemon=True)
        self.worker.start()

    def _read(self):
        try:
            while not self.closed.is_set():
                try:
                    sample = self.camera.capture()
                except CameraError as error:
                    sample = error
                try:
                    self.latest.get_nowait()
                except Empty:
                    pass
                self.latest.put_nowait(sample)
                if isinstance(sample, CameraError):
                    self.closed.wait(.02)
        finally:
            # Only the capture worker owns the device, even when read blocks.
            self.camera.close()

    def capture(self):
        try:
            sample = self.latest.get(timeout=.05)
        except Empty:
            raise CameraError('Experimental camera frame unavailable') from None
        if isinstance(sample, CameraError):
            raise sample
        return sample

    def close(self):
        self.closed.set()
        self.worker.join(timeout=.2)
