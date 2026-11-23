"""Webcam USB rời qua OpenCV cho phần nhận diện lá."""

class CameraUSB:
    def __init__(self, index, width=1280, height=720):
        import cv2
        self.cv2 = cv2
        self.cam = cv2.VideoCapture(index, cv2.CAP_V4L2)
        if self.cam.isOpened() == False:
            self.cam.release()
            raise RuntimeError(f"Không mở được camera USB số {index}. Kiểm tra dây và --camera-index.")
        self.cam.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        self.cam.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.cam.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self.cam.set(cv2.CAP_PROP_FPS, 30)

    def _jpeg(self, preview=False):
        # Bỏ vài frame đệm để giảm khả năng lấy ảnh từ tư thế trước.
        for _ in range(3):
            ok, frame = self.cam.read()
            if ok == False or frame is None:
                raise RuntimeError("Không đọc được hình từ camera USB")
        if preview:
            h, w = frame.shape[:2]
            ratio = min(1, 640 / w, 480 / h)
            frame = self.cv2.resize(frame, (max(1, int(w * ratio)), max(1, int(h * ratio))))
        ok, jpeg = self.cv2.imencode(".jpg", frame, [self.cv2.IMWRITE_JPEG_QUALITY, 60 if preview else 90])
        if ok == False:
            raise RuntimeError("Không mã hóa được JPEG từ camera USB")
        return jpeg.tobytes()

    def preview(self):
        return self._jpeg(preview=True)

    def chup(self, path):
        path.write_bytes(self._jpeg())

    def close(self):
        self.cam.release()
