"""Preview JPEG 5 FPS toi da, 1 frame RAM, khong YOLO/ghi video."""

import threading, time, base64


class XemTrucTiep:
    def __init__(self, cam, post):
        self.cam, self.post = cam, post
        self.khoa = threading.Lock()
        self.stop = threading.Event()
        self.loi = None
        self.thread = threading.Thread(target=self.run, daemon=True)

    def start(self):
        self.thread.start()

    def run(self):
        while not self.stop.is_set():
            try:
                active = self.post("/api/live/yeu_cau", {})["bat"]
                if active and self.khoa.acquire(blocking=False):
                    try:
                        frame = self.cam.preview()
                    finally:
                        self.khoa.release()
                    self.post(
                        "/api/live/frame", {"jpeg": base64.b64encode(frame).decode()}
                    )
                self.loi = None
            except Exception as e:
                self.loi = str(e)
            self.stop.wait(0.2 if "active" in locals() and active else 1)

    def close(self):
        self.stop.set()
        self.thread.join(timeout=12)
