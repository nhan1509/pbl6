"""Nguồn CSI cố định nhận trạm. Trả ndarray BGR cho NhanVach/OpenCV."""

class NguonCameraTram:
    def __init__(self, cfg):
        if cfg.get('loai') != 'picamera2':
            raise ValueError('Camera trạm phải là picamera2 (CSI), không phải webcam lá')
        from picamera2 import Picamera2
        self.cam = Picamera2(camera_num=cfg.get('camera_num', 0))
        try:
            self.cam.configure(self.cam.create_video_configuration(
                main={'size': (cfg['width'], cfg['height']), 'format': 'RGB888'},
                controls={'FrameRate': cfg['fps']}, queue=False, buffer_count=4
            ))
            # Picamera2 RGB888 cho ndarray BGR, đúng với COLOR_BGR2HSV.
            self.cam.start()
        except Exception:
            self.cam.close()
            raise

    def doc(self):
        frame = self.cam.capture_array('main')
        if frame is None or frame.ndim != 3 or frame.shape[2] != 3:
            raise RuntimeError('Frame CSI không hợp lệ')
        return frame

    def close(self):
        try:
            self.cam.stop()
        finally:
            self.cam.close()
